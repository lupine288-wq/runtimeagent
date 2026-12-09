#!/usr/bin/env python3
import argparse
import csv
import os
import subprocess
import sys
import time
from pathlib import Path


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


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


def subject_slug(root, module_id):
    csv_path = root / "data" / "experiment_subjects.csv"
    with csv_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("module_id") == module_id:
                return row.get("slug", "")
    return ""


def best_random_from_import(root, module_id, version):
    best_csv = root / "results" / module_id / version / "imported_random" / "imported_random_best.csv"
    if best_csv.is_file():
        rows = read_rows(best_csv)
        if rows:
            return rows[0]

    runs_csv = root / "results" / module_id / version / "imported_random" / "imported_random_runs.csv"
    if runs_csv.is_file():
        rows = read_rows(runs_csv)
        passed = [row for row in rows if row.get("status") == "PASS" and row.get("runtime_seconds")]
        if passed:
            return min(passed, key=lambda row: float(row["runtime_seconds"]))

    raise RuntimeError("no imported random summary found for module {} version {}".format(module_id, version))


def write_csv(path, rows):
    fieldnames = [
        "module_id",
        "version",
        "random_run",
        "source_runtime_seconds",
        "rerun_status",
        "rerun_seconds",
        "run_dir",
        "order_file",
        "source_run_dir",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="Rerun only the imported best random order for one module.")
    parser.add_argument("module_id")
    parser.add_argument("version", nargs="?", default="0")
    parser.add_argument("agent_label", nargs="?", default="manual")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--heap", default="", help="Heap for Flowable reruns, e.g. 6g. Defaults to 8g.")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    best = best_random_from_import(root, args.module_id, args.version)
    order_file = Path(best["runtimeagent_order_file"])
    if not order_file.is_file():
        raise RuntimeError("missing best random order file: {}".format(order_file))

    stamp = time.strftime("%Y%m%d_%H%M%S")
    output_dir = root / "comparison_reruns" / args.agent_label / args.module_id / args.version / "random_best_only" / stamp
    label = "random_best_run_{}".format(best["random_run"])

    env = os.environ.copy()
    env["RUN_OUTPUT_DIR"] = str(output_dir)
    env["AGENT_KIND"] = args.agent_label
    env["AGENT_FEEDBACK_DIR"] = ""
    if subject_slug(root, args.module_id) == "flowable/flowable-engine":
        heap = args.heap or "8g"
        env.setdefault("OTOG_FLOWABLE_HEAP_FIX", "true")
        env["OTOG_JVM_HEAP"] = heap

    cmd = [
        "bash",
        str(root / "run_candidate_order.sh"),
        args.module_id,
        args.version,
        str(order_file),
        label,
    ]

    print("best_random=run_{} {}s".format(best["random_run"], best["runtime_seconds"]))
    print("order_file={}".format(order_file))
    print("rerun_output_dir={}".format(output_dir))
    if env.get("OTOG_FLOWABLE_HEAP_FIX") == "true":
        print("flowable_heap_fix=enabled")
        print("flowable_heap={}".format(env.get("OTOG_JVM_HEAP", "")))

    subprocess.call(cmd, cwd=str(root), env=env)

    run_dir = output_dir / "order_{}".format(label) / "run_1"
    seconds = read_seconds(run_dir)
    row = {
        "module_id": args.module_id,
        "version": args.version,
        "random_run": best["random_run"],
        "source_runtime_seconds": best["runtime_seconds"],
        "rerun_status": read_status(run_dir),
        "rerun_seconds": "" if seconds is None else "{:.6f}".format(seconds),
        "run_dir": str(run_dir),
        "order_file": str(order_file),
        "source_run_dir": best.get("source_run_dir", ""),
    }

    result_csv = output_dir / "rerun_best_random.csv"
    write_csv(result_csv, [row])
    print("rerun_status={} {}".format(row["rerun_status"], "" if not row["rerun_seconds"] else row["rerun_seconds"] + "s"))
    print("rerun_csv={}".format(result_csv))
    return 0 if row["rerun_status"] == "PASS" else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("error: {}".format(exc), file=sys.stderr)
        raise SystemExit(1)
