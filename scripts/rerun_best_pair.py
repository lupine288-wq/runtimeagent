#!/usr/bin/env python3
import argparse
import csv
import os
import subprocess
import sys
import time
from pathlib import Path


def read_csv_one(path):
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise RuntimeError("empty summary CSV: {}".format(path))
    return rows[0]


def read_status(run_dir):
    path = run_dir / "status"
    if not path.exists():
        return "NOT_RUN"
    return path.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()


def read_seconds(run_dir):
    path = run_dir / "wall_time.txt"
    try:
        start, end = path.read_text(encoding="utf-8").strip().split()[:2]
        return float(end) - float(start)
    except Exception:
        return None


def write_csv(path, rows):
    fieldnames = [
        "kind",
        "label",
        "status",
        "seconds",
        "run_dir",
        "order_file",
        "source_summary_csv",
        "source_session",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def latest_summary(root, module_id, version, agent, mode):
    base = root / "results" / module_id / version / agent / "mode{}".format(mode)
    summaries = sorted(base.glob("*/summary.csv"), key=lambda path: path.stat().st_mtime)
    if not summaries:
        raise RuntimeError("no summary.csv found under {}".format(base))
    return summaries[-1]


def run_order(root, module_id, version, agent, output_dir, order_file, label):
    env = os.environ.copy()
    env["RUN_OUTPUT_DIR"] = str(output_dir)
    env["AGENT_KIND"] = agent
    env["AGENT_FEEDBACK_DIR"] = ""
    cmd = [
        "bash",
        str(root / "run_candidate_order.sh"),
        module_id,
        version,
        str(order_file),
        label,
    ]
    subprocess.call(cmd, cwd=str(root), env=env)
    return output_dir / "order_{}".format(label) / "run_1"


def main():
    parser = argparse.ArgumentParser(description="Rerun latest random-best and agent-best orders without prompting the agent.")
    parser.add_argument("module_id")
    parser.add_argument("agent", help="codex or claude")
    parser.add_argument("mode", help="1, 2, or 3")
    parser.add_argument("version", nargs="?", default="0")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args()

    root = Path(args.root).resolve()
    summary_csv = latest_summary(root, args.module_id, args.version, args.agent, args.mode)
    summary = read_csv_one(summary_csv)
    source_session = summary_csv.parent.name

    random_order = summary.get("random_best_original_order_file") or summary.get("random_best_order_file")
    agent_order = summary.get("agent_best_order_file")
    if not random_order:
        raise RuntimeError("summary has no random best order file: {}".format(summary_csv))
    if not agent_order:
        raise RuntimeError("summary has no agent best order file: {}".format(summary_csv))

    random_order = Path(random_order)
    agent_order = Path(agent_order)
    if not random_order.is_file():
        raise RuntimeError("missing random best order file: {}".format(random_order))
    if not agent_order.is_file():
        raise RuntimeError("missing agent best order file: {}".format(agent_order))

    stamp = time.strftime("%Y%m%d_%H%M%S")
    output_dir = root / "comparison_reruns" / args.agent / args.module_id / args.version / "mode{}".format(args.mode) / "{}_{}".format(source_session, stamp)
    result_csv = root / "results" / args.module_id / args.version / args.agent / "mode{}".format(args.mode) / source_session / "rerun_best_pair_{}.csv".format(stamp)

    print("source_summary_csv={}".format(summary_csv))
    print("source_session={}".format(source_session))
    print("rerun_output_dir={}".format(output_dir))

    random_run_dir = run_order(root, args.module_id, args.version, args.agent, output_dir, random_order, "random_best_again")
    agent_run_dir = run_order(root, args.module_id, args.version, args.agent, output_dir, agent_order, "agent_best_again")

    rows = []
    for kind, label, run_dir, order_file in [
        ("random", "random_best_again", random_run_dir, random_order),
        ("agent", "agent_best_again", agent_run_dir, agent_order),
    ]:
        seconds = read_seconds(run_dir)
        rows.append({
            "kind": kind,
            "label": label,
            "status": read_status(run_dir),
            "seconds": "" if seconds is None else "{:.6f}".format(seconds),
            "run_dir": str(run_dir),
            "order_file": str(order_file),
            "source_summary_csv": str(summary_csv),
            "source_session": source_session,
        })

    write_csv(result_csv, rows)
    write_csv(output_dir / "rerun_best_pair.csv", rows)

    random_seconds = read_seconds(random_run_dir)
    agent_seconds = read_seconds(agent_run_dir)
    print("random_best_again={} {}".format(read_status(random_run_dir), "" if random_seconds is None else "{:.6f}s".format(random_seconds)))
    print("agent_best_again={} {}".format(read_status(agent_run_dir), "" if agent_seconds is None else "{:.6f}s".format(agent_seconds)))
    if random_seconds is not None and agent_seconds is not None:
        if agent_seconds < random_seconds:
            print("agent_vs_random=better {:.6f}s".format(random_seconds - agent_seconds))
        elif agent_seconds > random_seconds:
            print("agent_vs_random=worse {:.6f}s".format(agent_seconds - random_seconds))
        else:
            print("agent_vs_random=tie 0.000000s")
    print("rerun_csv={}".format(result_csv))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("error: {}".format(exc), file=sys.stderr)
        sys.exit(1)
