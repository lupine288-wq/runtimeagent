import os
import json
import re
import select
import signal
import subprocess
import sys
import time


def main():
    if len(sys.argv) != 9:
        print("usage: run_agent_with_timeout.py <seconds> <command> <prompt_file> <log_file> <metadata_file> <orders_dir> <max_orders> <max_total_tokens>", file=sys.stderr)
        sys.exit(2)

    seconds = int(float(sys.argv[1]))
    command = sys.argv[2]
    prompt_file = sys.argv[3]
    log_file = sys.argv[4]
    metadata_file = sys.argv[5]
    orders_dir = sys.argv[6]
    max_orders = int(sys.argv[7])
    max_tokens = int(sys.argv[8]) if sys.argv[8] else 0

    with open(prompt_file, encoding="utf-8") as handle:
        prompt = handle.read()

    def order_state():
        if not os.path.isdir(orders_dir):
            return {}
        state = {}
        for name in os.listdir(orders_dir):
            path = os.path.join(orders_dir, name)
            if os.path.isfile(path):
                try:
                    state[name] = os.path.getmtime(path)
                except OSError:
                    pass
        return state

    initial_orders = order_state()

    def session_order_files():
        current = order_state()
        paths = [
            os.path.join(orders_dir, name)
            for name, mtime in current.items()
            if name not in initial_orders or mtime > initial_orders[name]
        ]
        return sorted(paths)

    def count_session_orders():
        return len(session_order_files())

    def count_session_runs(started_at):
        runs_dir = os.environ.get("AGENT_RUNS_DIR", "")
        if not runs_dir or not os.path.isdir(runs_dir):
            return 0
        count = 0
        for dirpath, _dirnames, filenames in os.walk(runs_dir):
            if "status" not in filenames or "wall_time.txt" not in filenames:
                continue
            marker = os.path.join(dirpath, "wall_time.txt")
            try:
                if os.path.getmtime(marker) >= started_at:
                    count += 1
            except OSError:
                pass
        return count

    def current_tokens():
        if not os.path.exists(log_file):
            return 0
        try:
            with open(log_file, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            return 0
        total_tokens = 0
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    event = {}
                stack = [event]
                while stack:
                    item = stack.pop()
                    if isinstance(item, dict):
                        if "usage" in item and isinstance(item["usage"], dict):
                            usage = item["usage"]
                            total_tokens += int(usage.get("total_tokens") or 0)
                            if not usage.get("total_tokens"):
                                total_tokens += int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
                                total_tokens += int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
                        stack.extend(item.values())
                    elif isinstance(item, list):
                        stack.extend(item)
        return total_tokens

    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    started_at = time.time()
    exit_code = 0
    timed_out = False
    runtime_pattern = re.compile(r"Candidate order '[^']+' runtime was [0-9.]+s\.")
    printed_runtime_lines = set()

    def handle_output(line, log):
        log.write(line)
        log.flush()
        for sentence in runtime_pattern.findall(line):
            if sentence not in printed_runtime_lines:
                print(sentence, flush=True)
                printed_runtime_lines.add(sentence)

    with open(log_file, "w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            command,
            shell=True,
            executable="/bin/bash",
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1,
            start_new_session=True,
        )
        proc.stdin.write(prompt)
        proc.stdin.close()
        try:
            while True:
                while True:
                    ready, _, _ = select.select([proc.stdout], [], [], 0)
                    if not ready:
                        break
                    line = proc.stdout.readline()
                    if not line:
                        break
                    handle_output(line, log)
                exit_code = proc.poll()
                if exit_code is not None:
                    for line in proc.stdout:
                        handle_output(line, log)
                    break
                elapsed = time.time() - started_at
                orders = count_session_orders()
                measured_runs = count_session_runs(started_at)
                if elapsed >= seconds:
                    timed_out = True
                    exit_code = 124
                    log.write(f"\n[STOP] time budget reached after {seconds} seconds\n")
                    break
                if max_orders > 0 and os.environ.get("AGENT_MODE") == "2" and measured_runs >= max_orders:
                    exit_code = 0
                    log.write(f"\n[STOP] max measured candidate runs reached: {measured_runs}/{max_orders}\n")
                    break
                if max_orders > 0 and os.environ.get("AGENT_MODE") == "2" and orders >= max_orders:
                    exit_code = 0
                    log.write(f"\n[STOP] max generated ranked orders reached: {orders}/{max_orders}\n")
                    break
                if max_orders > 0 and os.environ.get("AGENT_MODE") != "2" and orders >= max_orders:
                    exit_code = 0
                    log.write(f"\n[STOP] max generated orders reached: {orders}/{max_orders}\n")
                    break
                time.sleep(0.5)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()

    ended_at = time.time()
    metadata = {
        "command": command,
        "prompt_file": prompt_file,
        "log_file": log_file,
        "budget_seconds": seconds,
        "started_at": started_at,
        "ended_at": ended_at,
        "elapsed_seconds": ended_at - started_at,
        "timed_out": timed_out,
        "exit_code": exit_code,
        "generated_orders": count_session_orders(),
        "measured_candidate_runs": count_session_runs(started_at),
        "generated_order_files": session_order_files(),
        "max_orders": max_orders,
        "max_total_tokens": max_tokens,
        "feedback_dir": os.environ.get("AGENT_FEEDBACK_DIR", ""),
        "agent_runs_dir": os.environ.get("AGENT_RUNS_DIR", ""),
        "agent_mode": os.environ.get("AGENT_MODE", ""),
        "visible_random_csv": os.environ.get("AGENT_VISIBLE_RANDOM_CSV", ""),
        "api_version": os.environ.get("AGENT_API_VERSION", ""),
        "model": os.environ.get("AGENT_MODEL", ""),
    }
    os.makedirs(os.path.dirname(metadata_file), exist_ok=True)
    with open(metadata_file, "w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2, sort_keys=True)
        handle.write("\n")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
