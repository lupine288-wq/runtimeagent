#!/usr/bin/env python3
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from summarize_experiment import parse_agent_usage


def read_status(run_dir):
    path = run_dir / "status"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()


def duration(run_dir):
    try:
        start, end = (run_dir / "wall_time.txt").read_text(encoding="utf-8").strip().split()[:2]
        return float(end) - float(start)
    except Exception:
        return None


def tests_csv_seconds(path):
    if not path.is_file():
        return None
    total = 0.0
    saw = False
    with path.open(newline="", encoding="utf-8", errors="replace") as handle:
        for row in csv.DictReader(handle):
            saw = True
            times = [float(part) for part in (row.get("times") or "").split(";") if part.strip()]
            if times:
                total += sum(times)
            else:
                total += float((row.get("avg_time") or "0").strip() or 0)
    return total if saw else None


def historical_run(root, module_id, abs_version):
    version = f"-{abs_version}"
    order_dir = root / "prev_runs" / module_id / version / f"order_{abs_version}"
    run_dir = order_dir / "run_1"
    if not run_dir.is_dir():
        run_dir = order_dir
    order_file = run_dir / "order.txt"
    if not order_file.is_file():
        order_file = order_dir / "order.txt"
    tests_csv = run_dir / "tests.csv"
    if not tests_csv.is_file():
        tests_csv = order_dir / "tests.csv"
    status = read_status(run_dir) or ("PASS" if tests_csv.is_file() else "")
    seconds = duration(run_dir)
    if seconds is None:
        seconds = tests_csv_seconds(tests_csv)
    if status != "PASS" or seconds is None or not order_file.is_file():
        raise RuntimeError(f"no PASS historical run for module {module_id} version {version} at {order_dir}")
    return {
        "version": version,
        "abs_version": abs_version,
        "order_label": f"order_{abs_version}",
        "seconds": seconds,
        "run_dir": str(run_dir),
        "order_file": str(order_file),
        "tests_csv": str(tests_csv) if tests_csv.is_file() else "",
    }


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def adapt(root, source_order, target_test_list, output_order):
    output_order.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            str(root / "otog_tool" / "scripts" / "order_adapter.py"),
            str(source_order),
            str(target_test_list),
            str(output_order),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )


def prepare(args):
    root = Path(args.root).resolve()
    session_dir = Path(args.session_dir).resolve()
    module_id = args.module_id
    target_version = args.target_version
    target_test_list = root / "runs" / module_id / target_version / "test_list.txt"
    if not target_test_list.is_file():
        raise RuntimeError(f"missing V{target_version} test list: {target_test_list}")

    context_abs = list(range(args.context_start, args.context_end + 1))
    budget_abs = list(range(args.budget_start, args.budget_start + args.budget_count))
    adapted_dir = session_dir / "adapted_historical_orders"
    context_rows = []
    for abs_version in context_abs:
        row = historical_run(root, module_id, abs_version)
        adapted = adapted_dir / f"vminus{abs_version}_to_v{target_version}.txt"
        adapt(root, Path(row["order_file"]), target_test_list, adapted)
        row["adapted_v0_order_file"] = str(adapted)
        context_rows.append(row)

    budget_rows = [historical_run(root, module_id, abs_version) for abs_version in budget_abs]
    budget_seconds = sum(row["seconds"] for row in budget_rows)
    best = min(context_rows, key=lambda row: row["seconds"])
    label = f"{args.context_start}to{args.context_end}"

    context_csv = session_dir / f"historical_context_{label}.csv"
    budget_csv = session_dir / f"historical_budget_{args.budget_start}to{args.budget_start + args.budget_count - 1}.csv"
    fields = [
        "version",
        "abs_version",
        "order_label",
        "seconds",
        "run_dir",
        "order_file",
        "tests_csv",
        "adapted_v0_order_file",
    ]
    write_csv(context_csv, context_rows, fields)
    write_csv(budget_csv, budget_rows, [field for field in fields if field != "adapted_v0_order_file"])

    metadata = {
        "module_id": module_id,
        "target_version": target_version,
        "range_label": label,
        "context_start": args.context_start,
        "context_end": args.context_end,
        "context_versions": [f"-{value}" for value in context_abs],
        "budget_start": args.budget_start,
        "budget_count": args.budget_count,
        "budget_end": args.budget_start + args.budget_count - 1,
        "budget_versions": [f"-{value}" for value in budget_abs],
        "budget_seconds": budget_seconds,
        "context_csv": str(context_csv),
        "budget_csv": str(budget_csv),
        "historical_best_version": best["version"],
        "historical_best_seconds": best["seconds"],
        "historical_best_order_file": best["order_file"],
        "historical_best_adapted_order_file": best["adapted_v0_order_file"],
        "target_test_list": str(target_test_list),
    }
    meta_file = session_dir / "historical_mode4.json"
    meta_file.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(metadata, sort_keys=True))


def status(run_dir):
    value = read_status(Path(run_dir))
    return value or "NOT_RUN"


def seconds(run_dir):
    value = duration(Path(run_dir))
    return "" if value is None else f"{value:.6f}"


def candidate_rows(agent_run_dir):
    rows = []
    base = Path(agent_run_dir)
    if not base.is_dir():
        return rows
    for order_dir in sorted(base.iterdir(), key=lambda path: path.name):
        run_dir = order_dir / "run_1"
        if not run_dir.is_dir():
            continue
        label = order_dir.name[len("order_"):] if order_dir.name.startswith("order_") else order_dir.name
        sec = duration(run_dir)
        rows.append({
            "label": label,
            "status": status(run_dir),
            "seconds": sec,
            "run_dir": str(run_dir),
            "order_file": str(run_dir / "order.txt"),
        })
    return rows


def symlink_force(src, dst):
    if dst.exists() or dst.is_symlink():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.symlink_to(src, target_is_directory=Path(src).is_dir())


def update_overview(root):
    rows = []
    base = root / "results_historical"
    for path in base.glob("*/*/*/mode4/*/*/summary.csv"):
        with path.open(newline="", encoding="utf-8") as handle:
            data = next(csv.DictReader(handle), None)
        if not data:
            continue
        rows.append({
            "agent": data.get("agent", ""),
            "module_id": data.get("module_id", ""),
            "version": data.get("target_version", ""),
            "mode": "4",
            "historical_range": data.get("historical_range", ""),
            "session": data.get("session", ""),
            "historical_best_runtime": data.get("historical_best_v0_rerun_seconds", ""),
            "mode_best_runtime": data.get("agent_best_seconds", ""),
            "best": data.get("best", ""),
            "summary_csv": str(path),
        })
    rows.sort(key=lambda row: (row["module_id"], row["agent"], row["historical_range"], row["session"]))
    if rows:
        write_csv(
            base / "results_overview.csv",
            rows,
            ["agent", "module_id", "version", "mode", "historical_range", "session", "historical_best_runtime", "mode_best_runtime", "best", "summary_csv"],
        )


def summarize(args):
    root = Path(args.root).resolve()
    result_dir = Path(args.result_dir).resolve()
    session_dir = Path(args.session_dir).resolve()
    with (session_dir / "historical_mode4.json").open(encoding="utf-8") as handle:
        hist = json.load(handle)
    with Path(args.metadata_file).open(encoding="utf-8") as handle:
        agent_meta = json.load(handle)
    usage = parse_agent_usage(str(agent_meta.get("log_file", "")), args.metadata_file)

    candidates = candidate_rows(args.agent_run_dir)
    passed = [row for row in candidates if row["status"] == "PASS" and row["seconds"] is not None]
    best_agent = min(passed, key=lambda row: row["seconds"]) if passed else None
    hist_run_dir = Path(args.comparison_dir) / "order_historical_best_v0_rerun" / "run_1"
    hist_status = status(hist_run_dir)
    hist_seconds_value = duration(hist_run_dir)
    hist_seconds = "" if hist_seconds_value is None else f"{hist_seconds_value:.6f}"
    best = ""
    if best_agent and hist_seconds_value is not None:
        best = "mode" if best_agent["seconds"] < hist_seconds_value else "historical"

    comparison_rows = [{
        "kind": "historical_context_best",
        "agent": "",
        "module_id": args.module_id,
        "target_version": args.target_version,
        "label": hist["historical_best_version"],
        "status": "PASS",
        "seconds": f'{float(hist["historical_best_seconds"]):.6f}',
        "run_dir": "",
        "order_file": hist["historical_best_order_file"],
    }, {
        "kind": "historical_best_v0_rerun",
        "agent": "",
        "module_id": args.module_id,
        "target_version": args.target_version,
        "label": "historical_best_v0_rerun",
        "status": hist_status,
        "seconds": hist_seconds,
        "run_dir": str(hist_run_dir),
        "order_file": str(hist_run_dir / "order.txt"),
    }]
    for row in candidates:
        comparison_rows.append({
            "kind": "agent_candidate",
            "agent": args.agent,
            "module_id": args.module_id,
            "target_version": args.target_version,
            "label": row["label"],
            "status": row["status"],
            "seconds": "" if row["seconds"] is None else f'{row["seconds"]:.6f}',
            "run_dir": row["run_dir"],
            "order_file": row["order_file"],
        })
    if best_agent:
        comparison_rows.append({
            "kind": "agent_best",
            "agent": args.agent,
            "module_id": args.module_id,
            "target_version": args.target_version,
            "label": best_agent["label"],
            "status": best_agent["status"],
            "seconds": f'{best_agent["seconds"]:.6f}',
            "run_dir": best_agent["run_dir"],
            "order_file": best_agent["order_file"],
        })

    result_dir.mkdir(parents=True, exist_ok=True)
    fields = ["kind", "agent", "module_id", "target_version", "label", "status", "seconds", "run_dir", "order_file"]
    write_csv(result_dir / "comparison.csv", comparison_rows, fields)

    summary = {
        "module_id": args.module_id,
        "target_version": args.target_version,
        "agent": args.agent,
        "mode": "4",
        "session": result_dir.name,
        "historical_range": hist["range_label"],
        "historical_context_csv": hist["context_csv"],
        "historical_budget_csv": hist["budget_csv"],
        "historical_budget_seconds": f'{float(hist["budget_seconds"]):.6f}',
        "historical_best_version": hist["historical_best_version"],
        "historical_best_original_seconds": f'{float(hist["historical_best_seconds"]):.6f}',
        "historical_best_original_order_file": hist["historical_best_order_file"],
        "historical_best_v0_order_file": hist["historical_best_adapted_order_file"],
        "historical_best_v0_rerun_status": hist_status,
        "historical_best_v0_rerun_seconds": hist_seconds,
        "historical_best_v0_rerun_path": str(hist_run_dir),
        "agent_generated_orders": str(agent_meta.get("generated_orders", "")),
        "agent_measured_candidate_runs": str(agent_meta.get("measured_candidate_runs", "")),
        "agent_best_run_no": "" if not best_agent else best_agent["label"],
        "agent_best_seconds": "" if not best_agent else f'{best_agent["seconds"]:.6f}',
        "agent_best_run_path": "" if not best_agent else best_agent["run_dir"],
        "agent_best_order_file": "" if not best_agent else best_agent["order_file"],
        "best": best,
        "agent_prompt_file": str(agent_meta.get("prompt_file", "")),
        "agent_log_file": str(agent_meta.get("log_file", "")),
        "agent_metadata_file": args.metadata_file,
        "agent_command": str(agent_meta.get("command", "")),
        "agent_budget_seconds": str(agent_meta.get("budget_seconds", "")),
        "agent_elapsed_seconds": f'{float(agent_meta.get("elapsed_seconds") or 0):.6f}',
        "agent_exit_code": str(agent_meta.get("exit_code", "")),
        "agent_timed_out": str(agent_meta.get("timed_out", "")),
        "context_versions": " ".join(hist["context_versions"]),
        "budget_versions": " ".join(hist["budget_versions"]),
    }
    summary.update({
        "agent_input_tokens": usage.get("agent_input_tokens", ""),
        "agent_output_tokens": usage.get("agent_output_tokens", ""),
        "agent_total_tokens": usage.get("agent_total_tokens", ""),
        "agent_api_cost": usage.get("agent_api_cost", ""),
        "agent_api_version": usage.get("agent_api_version", ""),
        "agent_model": usage.get("agent_model", ""),
        "agent_tools_used": usage.get("agent_tools_used", ""),
    })
    write_csv(result_dir / "summary.csv", [summary], list(summary.keys()))

    best_dir = result_dir / "best_orders"
    best_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(hist["historical_best_adapted_order_file"], best_dir / "historical_best_v0_order.txt")
    if hist_run_dir.exists():
        symlink_force(hist_run_dir, best_dir / "historical_best_v0_rerun_logs")
    if best_agent:
        shutil.copyfile(best_agent["order_file"], best_dir / "agent_best_order.txt")
        symlink_force(best_agent["run_dir"], best_dir / "agent_best_logs")
    write_csv(best_dir / "best_order_runtimes.csv", comparison_rows, fields)
    update_overview(root)

    print(f"historical_best_v0_rerun={hist_status} {hist_seconds}s")
    if best_agent:
        print(f"agent_best={best_agent['label']} {best_agent['seconds']:.6f}s")
    if best:
        print(f"agent_best_vs_historical_best_v0_rerun={best}")
    print(f"summary_csv={result_dir / 'comparison.csv'}")
    print(f"experiment_summary_csv={result_dir / 'summary.csv'}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--root", required=True)
    prep.add_argument("--module-id", required=True)
    prep.add_argument("--target-version", default="0")
    prep.add_argument("--session-dir", required=True)
    prep.add_argument("--context-start", type=int, required=True)
    prep.add_argument("--context-end", type=int, required=True)
    prep.add_argument("--budget-start", type=int, required=True)
    prep.add_argument("--budget-count", type=int, required=True)
    summ = sub.add_parser("summary")
    summ.add_argument("--root", required=True)
    summ.add_argument("--module-id", required=True)
    summ.add_argument("--target-version", default="0")
    summ.add_argument("--agent", required=True)
    summ.add_argument("--session-dir", required=True)
    summ.add_argument("--agent-run-dir", required=True)
    summ.add_argument("--comparison-dir", required=True)
    summ.add_argument("--result-dir", required=True)
    summ.add_argument("--metadata-file", required=True)
    args = parser.parse_args()
    if args.cmd == "prepare":
        prepare(args)
    elif args.cmd == "summary":
        summarize(args)


if __name__ == "__main__":
    main()
