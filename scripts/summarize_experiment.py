import csv
import json
import os
import re
import shutil
import sys
from collections import Counter


def wall_bounds(path):
    try:
        with open(path, encoding="utf-8") as handle:
            start, end = handle.read().strip().split()[:2]
        return float(start), float(end)
    except Exception:
        return None


def duration(path):
    bounds = wall_bounds(path)
    if bounds is None:
        return None
    start, end = bounds
    return end - start


def status(run_dir):
    path = os.path.join(run_dir, "status")
    if not os.path.exists(path):
        return "NOT_RUN"
    with open(path, encoding="utf-8") as handle:
        return handle.readline().strip()


def baseline(root, module_id, version, repeats):
    rows = []
    for i in range(1, repeats + 1):
        run_dir = os.path.join(root, "runs", module_id, version, f"order_random_{i}", "run_1")
        rows.append({
            "run": i,
            "status": status(run_dir),
            "seconds": duration(os.path.join(run_dir, "wall_time.txt")),
            "dir": run_dir,
            "order_file": os.path.join(root, "orders", module_id, version, f"random_{i}.txt"),
        })
    passed = [row for row in rows if row["status"] == "PASS" and row["seconds"] is not None]
    total = sum(row["seconds"] for row in passed)
    best = min(passed, key=lambda row: row["seconds"]) if passed else None
    return rows, passed, total, best


def baseline_window(root, module_id, version, start, end):
    rows, _passed, _total, _best = baseline(root, module_id, version, end)
    selected = rows[start - 1:end]
    passed = [row for row in selected if row["status"] == "PASS" and row["seconds"] is not None]
    total = sum(row["seconds"] for row in passed)
    best = min(passed, key=lambda row: row["seconds"]) if passed else None
    return selected, passed, total, best


def candidate_rows(root, agent, module_id, version, started_at=0, deadline=0, base_dir=""):
    base = base_dir or os.path.join(root, "agent_runs", agent, module_id, version)
    if not os.path.isdir(base):
        return []

    rows = []
    for order_dir_name in sorted(os.listdir(base)):
        run_dir = os.path.join(base, order_dir_name, "run_1")
        if not os.path.isdir(run_dir):
            continue
        marker = os.path.join(run_dir, "wall_time.txt")
        if started_at:
            bounds = wall_bounds(marker)
            if bounds is None:
                continue
            _start, end = bounds
            if end < started_at:
                continue
            if deadline and end > deadline:
                continue
        label = order_dir_name[len("order_"):] if order_dir_name.startswith("order_") else order_dir_name
        rows.append({
            "label": label,
            "status": status(run_dir),
            "seconds": duration(os.path.join(run_dir, "wall_time.txt")),
            "dir": run_dir,
            "order_file": os.path.join(run_dir, "order.txt"),
        })
    return rows


def count_generated_orders(root, agent, module_id, version):
    base = os.path.join(root, "agent_orders", agent, module_id, version)
    if not os.path.isdir(base):
        return 0
    return sum(
        1
        for name in os.listdir(base)
        if os.path.isfile(os.path.join(base, name))
    )


def parse_agent_usage(agent_log, metadata_file):
    usage = {
        "agent_input_tokens": "",
        "agent_output_tokens": "",
        "agent_total_tokens": "",
        "agent_api_cost": "",
        "agent_api_version": "",
        "agent_model": "",
        "agent_command": "",
        "agent_budget_seconds": "",
        "agent_elapsed_seconds": "",
        "agent_exit_code": "",
        "agent_timed_out": "",
        "agent_max_orders": "",
        "agent_max_total_tokens": "",
        "agent_generated_orders_at_stop": "",
        "agent_measured_candidate_runs_at_stop": "",
        "agent_tools_used": "",
        "agent_prompt_file": "",
        "agent_log_file": "",
        "agent_metadata_file": "",
        "agent_feedback_dir": "",
        "agent_mode": "",
        "visible_random_csv": "",
        "random_best_rerun_status": "",
        "random_best_rerun_seconds": "",
        "random_best_rerun_path": "",
    }

    if metadata_file and os.path.exists(metadata_file):
        with open(metadata_file, encoding="utf-8") as handle:
            metadata = json.load(handle)
        usage["agent_api_version"] = str(metadata.get("api_version", ""))
        usage["agent_model"] = str(metadata.get("model", ""))
        usage["agent_command"] = str(metadata.get("command", ""))
        usage["agent_prompt_file"] = str(metadata.get("prompt_file", ""))
        usage["agent_log_file"] = str(metadata.get("log_file", ""))
        usage["agent_metadata_file"] = metadata_file
        usage["agent_feedback_dir"] = str(metadata.get("feedback_dir", ""))
        usage["agent_mode"] = str(metadata.get("agent_mode", ""))
        usage["visible_random_csv"] = str(metadata.get("visible_random_csv", ""))
        rerun_dir = str(metadata.get("random_best_rerun_dir", ""))
        if rerun_dir:
            usage["random_best_rerun_status"] = status(rerun_dir)
            rerun_seconds = duration(os.path.join(rerun_dir, "wall_time.txt"))
            usage["random_best_rerun_seconds"] = "" if rerun_seconds is None else f"{rerun_seconds:.6f}"
            usage["random_best_rerun_path"] = rerun_dir
        usage["agent_budget_seconds"] = str(metadata.get("budget_seconds", ""))
        elapsed = metadata.get("elapsed_seconds", "")
        usage["agent_elapsed_seconds"] = "" if elapsed == "" else f"{float(elapsed):.6f}"
        usage["agent_exit_code"] = str(metadata.get("exit_code", ""))
        usage["agent_timed_out"] = str(metadata.get("timed_out", ""))
        usage["agent_max_orders"] = str(metadata.get("max_orders", ""))
        usage["agent_max_total_tokens"] = str(metadata.get("max_total_tokens", ""))
        usage["agent_generated_orders_at_stop"] = str(metadata.get("generated_orders", ""))
        usage["agent_measured_candidate_runs_at_stop"] = str(metadata.get("measured_candidate_runs", ""))

    text = ""
    if agent_log and os.path.exists(agent_log):
        with open(agent_log, encoding="utf-8", errors="replace") as handle:
            text = handle.read()

    if text:
        input_tokens = 0
        output_tokens = 0
        total_tokens = 0
        cost = None
        tools = Counter()

        def walk(value):
            if isinstance(value, dict):
                yield value
                for child in value.values():
                    yield from walk(child)
            elif isinstance(value, list):
                for child in value:
                    yield from walk(child)

        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            for item in walk(event):
                if "usage" in item and isinstance(item["usage"], dict):
                    usage_obj = item["usage"]
                    input_tokens += int(usage_obj.get("input_tokens") or usage_obj.get("prompt_tokens") or 0)
                    output_tokens += int(usage_obj.get("output_tokens") or usage_obj.get("completion_tokens") or 0)
                    total_tokens += int(usage_obj.get("total_tokens") or 0)
                if item.get("type") == "tool_use" and item.get("name"):
                    tools[str(item["name"])] += 1
                if item.get("tool_name"):
                    tools[str(item["tool_name"])] += 1
                for key in ("total_cost_usd", "cost_usd", "cost"):
                    if key in item:
                        try:
                            cost = float(str(item[key]).replace("$", ""))
                        except ValueError:
                            pass
                if not usage["agent_model"] and item.get("model"):
                    usage["agent_model"] = str(item["model"])
                if not usage["agent_api_version"] and item.get("api_version"):
                    usage["agent_api_version"] = str(item["api_version"])

        if input_tokens:
            usage["agent_input_tokens"] = str(input_tokens)
        if output_tokens:
            usage["agent_output_tokens"] = str(output_tokens)
        if total_tokens:
            usage["agent_total_tokens"] = str(total_tokens)
        elif input_tokens or output_tokens:
            usage["agent_total_tokens"] = str(input_tokens + output_tokens)
        if cost is not None:
            usage["agent_api_cost"] = f"{cost:.6f}"

        patterns = {
            "agent_input_tokens": [
                r'"input_tokens"\s*:\s*(\d+)',
                r'\binput tokens?\b[^0-9]*(\d+)',
                r'\bprompt tokens?\b[^0-9]*(\d+)',
            ],
            "agent_output_tokens": [
                r'"output_tokens"\s*:\s*(\d+)',
                r'\boutput tokens?\b[^0-9]*(\d+)',
                r'\bcompletion tokens?\b[^0-9]*(\d+)',
            ],
            "agent_total_tokens": [
                r'"total_tokens"\s*:\s*(\d+)',
                r'\btotal tokens?\b[^0-9]*(\d+)',
            ],
            "agent_api_cost": [
                r'"cost"\s*:\s*"?\$?([0-9]+(?:\.[0-9]+)?)"?',
                r'\bcost\b[^0-9$]*\$?([0-9]+(?:\.[0-9]+)?)',
            ],
            "agent_api_version": [
                r'"api_version"\s*:\s*"([^"]+)"',
                r'\bapi version\b\s*:?\s*([A-Za-z0-9_.:-]+)',
            ],
            "agent_model": [
                r'"model"\s*:\s*"([^"]+)"',
                r'\bmodel\b\s*:?\s*([A-Za-z0-9_.:-]+)',
            ],
        }
        for key, regexes in patterns.items():
            if usage[key]:
                continue
            for regex in regexes:
                match = re.search(regex, text, flags=re.IGNORECASE)
                if match:
                    usage[key] = match.group(1)
                    break

        if not tools:
            for regex in [
                r'"tool_name"\s*:\s*"([^"]+)"',
                r'"name"\s*:\s*"([^"]+)"\s*,\s*"type"\s*:\s*"tool',
                r'\btool(?:_use| use)?\b[^A-Za-z0-9_.-]+([A-Za-z0-9_.-]+)',
                r'\bRunning tool\b[^A-Za-z0-9_.-]+([A-Za-z0-9_.-]+)',
            ]:
                for name in re.findall(regex, text, flags=re.IGNORECASE):
                    if name.lower() not in {"tool", "use", "call"}:
                        tools[name] += 1
        if tools:
            usage["agent_tools_used"] = ";".join(f"{name}:{count}" for name, count in sorted(tools.items()))

    return usage


def write_csv(path, fieldnames, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def copy_if_exists(src, dst):
    if src and os.path.exists(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)


def write_best_artifacts(summary_csv, best, best_candidate, rerun_dir, rerun_seconds, agent_log):
    artifact_dir = os.path.join(os.path.dirname(summary_csv), "best_orders")
    os.makedirs(artifact_dir, exist_ok=True)
    rows = []

    def add_row(kind, label, seconds, run_dir, order_file):
        copy_if_exists(order_file, os.path.join(artifact_dir, f"{kind}_order.txt"))
        if run_dir:
            copy_if_exists(os.path.join(run_dir, "run_order.log"), os.path.join(artifact_dir, f"{kind}_run_order.log"))
            copy_if_exists(os.path.join(run_dir, "mvn.log"), os.path.join(artifact_dir, f"{kind}_mvn.log"))
            copy_if_exists(os.path.join(run_dir, "tests.csv"), os.path.join(artifact_dir, f"{kind}_tests.csv"))
        rows.append({
            "kind": kind,
            "label": label,
            "seconds": "" if seconds is None else f"{seconds:.6f}",
            "run_dir": run_dir or "",
            "order_file": order_file or "",
        })

    if best:
        add_row("random_best_original", f"run_{best['run']}", best["seconds"], best["dir"], best["order_file"])
    if rerun_dir:
        add_row("random_best_rerun", "random_best_rerun", rerun_seconds, rerun_dir, os.path.join(rerun_dir, "order.txt"))
    if best_candidate:
        add_row("agent_best", best_candidate["label"], best_candidate["seconds"], best_candidate["dir"], best_candidate["order_file"])
    copy_if_exists(agent_log, os.path.join(artifact_dir, "agent.log"))
    write_csv(os.path.join(artifact_dir, "best_order_runtimes.csv"), ["kind", "label", "seconds", "run_dir", "order_file"], rows)


def write_summary(root, module_id, version, repeats, agent, out_csv, summary_csv="", agent_log="", metadata_file=""):
    _rows, passed, total, best = baseline(root, module_id, version, repeats)
    started_at = 0
    deadline = 0
    agent_runs_dir = ""
    if metadata_file and os.path.exists(metadata_file):
        try:
            with open(metadata_file, encoding="utf-8") as handle:
                metadata = json.load(handle)
            started_at = float(metadata.get("started_at") or 0)
            agent_runs_dir = str(metadata.get("agent_runs_dir") or "")
            budget_seconds = float(metadata.get("budget_seconds") or 0)
            if started_at and budget_seconds:
                deadline = started_at + budget_seconds
        except Exception:
            started_at = 0
            deadline = 0
    candidates = candidate_rows(root, agent, module_id, version, started_at, deadline, agent_runs_dir)
    generated_orders = count_generated_orders(root, agent, module_id, version)
    passed_candidates = [row for row in candidates if row["status"] == "PASS" and row["seconds"] is not None]
    best_candidate = min(passed_candidates, key=lambda row: row["seconds"]) if passed_candidates else None

    detail_rows = []
    if best:
        detail_rows.append({
                "kind": "random_best_run",
                "agent": "",
                "module_id": module_id,
                "version": version,
                "label": f"run_{best['run']}",
                "status": best["status"],
                "seconds": f"{best['seconds']:.6f}",
                "random_total_seconds": f"{total:.6f}",
                "path": best["dir"],
                "order_file": best["order_file"],
            })
    for row in candidates:
        detail_rows.append({
            "kind": "agent_candidate",
            "agent": agent,
            "module_id": module_id,
            "version": version,
            "label": row["label"],
            "status": row["status"],
            "seconds": "" if row["seconds"] is None else f"{row['seconds']:.6f}",
            "random_total_seconds": f"{total:.6f}",
            "path": row["dir"],
            "order_file": row["order_file"],
        })
    if best_candidate:
        detail_rows.append({
                "kind": "agent_best",
                "agent": agent,
                "module_id": module_id,
                "version": version,
                "label": best_candidate["label"],
                "status": best_candidate["status"],
                "seconds": f"{best_candidate['seconds']:.6f}",
                "random_total_seconds": f"{total:.6f}",
                "path": best_candidate["dir"],
                "order_file": best_candidate["order_file"],
            })
    rerun_dir = ""
    if metadata_file and os.path.exists(metadata_file):
        try:
            with open(metadata_file, encoding="utf-8") as handle:
                rerun_dir = str(json.load(handle).get("random_best_rerun_dir", ""))
        except Exception:
            rerun_dir = ""
    rerun_seconds = None
    rerun_status = ""
    if rerun_dir:
        rerun_seconds = duration(os.path.join(rerun_dir, "wall_time.txt"))
        rerun_status = status(rerun_dir)
        detail_rows.append({
            "kind": "random_best_rerun",
            "agent": "",
            "module_id": module_id,
            "version": version,
            "label": "random_best_rerun",
            "status": rerun_status,
            "seconds": "" if rerun_seconds is None else f"{rerun_seconds:.6f}",
            "random_total_seconds": f"{total:.6f}",
            "path": rerun_dir,
            "order_file": os.path.join(rerun_dir, "order.txt"),
        })

    detail_fields = [
        "kind",
        "agent",
        "module_id",
        "version",
        "label",
        "status",
        "seconds",
        "random_total_seconds",
        "path",
        "order_file",
    ]
    write_csv(out_csv, detail_fields, detail_rows)

    if summary_csv:
        usage = parse_agent_usage(agent_log, metadata_file)
        random_best_run_no = "" if not best else best["run"]
        random_best_seconds = "" if not best else f"{best['seconds']:.6f}"
        random_best_run_path = "" if not best else best["dir"]
        random_best_order_file = "" if not best else best["order_file"]
        if rerun_status == "PASS" and rerun_seconds is not None:
            random_best_run_no = "random_best_rerun"
            random_best_seconds = f"{rerun_seconds:.6f}"
            random_best_run_path = rerun_dir
            random_best_order_file = os.path.join(rerun_dir, "order.txt")
        summary_row = {
            "module_id": module_id,
            "version": version,
            "agent": agent,
            "random_baseline_kind": "100_random_orders_one_run_each",
            "random_runs_expected": repeats,
            "random_runs_passed": len(passed),
            "random_total_seconds": f"{total:.6f}",
            "random_best_run_no": random_best_run_no,
            "random_best_seconds": random_best_seconds,
            "random_best_run_path": random_best_run_path,
            "random_best_order_file": random_best_order_file,
            "random_best_original_run_no": "" if not best else best["run"],
            "random_best_original_seconds": "" if not best else f"{best['seconds']:.6f}",
            "random_best_original_run_path": "" if not best else best["dir"],
            "random_best_original_order_file": "" if not best else best["order_file"],
            "agent_candidate_runs": len(candidates),
            "agent_generated_orders": generated_orders,
            "agent_passed_candidate_runs": len(passed_candidates),
            "agent_best_run_no": "" if not best_candidate else best_candidate["label"],
            "agent_best_seconds": "" if not best_candidate else f"{best_candidate['seconds']:.6f}",
            "agent_best_run_path": "" if not best_candidate else best_candidate["dir"],
            "agent_best_order_file": "" if not best_candidate else best_candidate["order_file"],
            "agent_prompt_file": "",
            "agent_log_file": "",
            "agent_metadata_file": "",
        }
        summary_row.update(usage)
        if usage.get("agent_generated_orders_at_stop"):
            summary_row["agent_generated_orders"] = usage["agent_generated_orders_at_stop"]
        write_csv(summary_csv, list(summary_row.keys()), [summary_row])
        write_best_artifacts(summary_csv, best, best_candidate, rerun_dir, rerun_seconds, agent_log)

    return total, best, best_candidate, len(passed), len(candidates), candidates, rerun_status, rerun_seconds


def main():
    if len(sys.argv) < 2:
        print("usage: summarize_experiment.py budget|summary ...", file=sys.stderr)
        sys.exit(2)

    cmd = sys.argv[1]
    if cmd == "budget":
        root, module_id, version, repeats = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
        _rows, passed, total, _best = baseline(root, module_id, version, repeats)
        if len(passed) != repeats:
            print(f"need {repeats} PASS random runs, found {len(passed)}", file=sys.stderr)
            sys.exit(1)
        print(f"{int(total)}")
        return

    if cmd == "budget_window":
        root, module_id, version = sys.argv[2], sys.argv[3], sys.argv[4]
        start, end = int(sys.argv[5]), int(sys.argv[6])
        _rows, passed, total, _best = baseline_window(root, module_id, version, start, end)
        expected = end - start + 1
        if len(passed) != expected:
            print(f"need {expected} PASS random runs in {start}-{end}, found {len(passed)}", file=sys.stderr)
            sys.exit(1)
        print(f"{int(total)}")
        return

    if cmd == "visible_random":
        root, module_id, version = sys.argv[2], sys.argv[3], sys.argv[4]
        start, end, out_csv = int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]
        rows, _passed, _total, _best = baseline_window(root, module_id, version, start, end)
        out_rows = []
        for row in rows:
            out_rows.append({
                "run": row["run"],
                "status": row["status"],
                "seconds": "" if row["seconds"] is None else f"{row['seconds']:.6f}",
                "run_dir": row["dir"],
                "order_file": row["order_file"],
            })
        write_csv(out_csv, ["run", "status", "seconds", "run_dir", "order_file"], out_rows)
        print(out_csv)
        return

    if cmd == "summary":
        root, module_id, version, repeats, agent, out_csv = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), sys.argv[6], sys.argv[7]
        summary_csv = sys.argv[8] if len(sys.argv) > 8 else ""
        agent_log = sys.argv[9] if len(sys.argv) > 9 else ""
        metadata_file = sys.argv[10] if len(sys.argv) > 10 else ""
        total, best, best_candidate, passed_count, candidate_count, candidates, rerun_status, rerun_seconds = write_summary(
            root, module_id, version, repeats, agent, out_csv, summary_csv, agent_log, metadata_file
        )
        print(f"random_pass_runs={passed_count}")
        print(f"random_total_seconds={total:.6f}")
        if best:
            print(f"random_best=run_{best['run']} {best['seconds']:.6f}s")
        print(f"agent_candidates={candidate_count}")
        for row in candidates:
            seconds = "" if row["seconds"] is None else f" {row['seconds']:.6f}s"
            print(f"agent_candidate={row['label']} {row['status']}{seconds}")
        if best_candidate:
            print(f"agent_best={best_candidate['label']} {best_candidate['seconds']:.6f}s")
        if rerun_status:
            rerun_value = "" if rerun_seconds is None else f" {rerun_seconds:.6f}s"
            print(f"random_best_rerun={rerun_status}{rerun_value}")
        if best_candidate and rerun_status == "PASS" and rerun_seconds is not None:
            delta = best_candidate["seconds"] - rerun_seconds
            verdict = "better" if delta < 0 else "worse" if delta > 0 else "same"
            print(f"agent_best_vs_random_best_rerun={verdict} {abs(delta):.6f}s")
        print(f"summary_csv={out_csv}")
        if summary_csv:
            print(f"experiment_summary_csv={summary_csv}")
        return

    print(f"unknown command: {cmd}", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
