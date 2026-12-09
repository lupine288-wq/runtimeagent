#!/usr/bin/env python3
import argparse
import csv
import os
import re
import shutil
import sys
from pathlib import Path


def read_first_line(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
    except Exception:
        return ""


def wall_seconds(path):
    try:
        start, end = path.read_text(encoding="utf-8").strip().split()[:2]
        return float(end) - float(start)
    except Exception:
        return None


def tests_csv_summary(path):
    if not path.is_file():
        return None, None
    total = 0.0
    saw_row = False
    with path.open(newline="", encoding="utf-8", errors="replace") as handle:
        for row in csv.DictReader(handle):
            saw_row = True
            times = [
                float(part)
                for part in (row.get("times") or "").split(";")
                if part.strip()
            ]
            if times:
                total += sum(times)
            else:
                total += float((row.get("avg_time") or "0").strip() or 0)
    return ("PASS" if saw_row else None), total if saw_row else None


def natural_key(path):
    parts = re.split(r"(\d+)", path.name)
    return [int(part) if part.isdigit() else part for part in parts]


def discover_runs(source_dir):
    order_dirs = [
        path for path in sorted(source_dir.iterdir(), key=natural_key)
        if path.is_dir() and path.name.startswith("order_")
    ]
    non_random_dirs = [path for path in order_dirs if not path.name.startswith("order_random_")]
    if non_random_dirs:
        order_dirs = non_random_dirs

    candidates = []
    for order_dir in order_dirs:
        source_run = order_dir / "run_1"
        if not source_run.is_dir():
            source_run = order_dir
        if not source_run.is_dir():
            continue
        order_file = source_run / "order.txt"
        if not order_file.is_file():
            order_file = order_dir / "order.txt"
        tests_csv = source_run / "tests.csv"
        if not tests_csv.is_file():
            tests_csv = order_dir / "tests.csv"
        status = read_first_line(source_run / "status")
        seconds = wall_seconds(source_run / "wall_time.txt")
        if not status or seconds is None:
            csv_status, csv_seconds = tests_csv_summary(tests_csv)
            status = status or csv_status
            seconds = seconds if seconds is not None else csv_seconds
        if status != "PASS" or seconds is None or not order_file.is_file() or order_file.stat().st_size == 0:
            continue
        candidates.append((order_dir.name, source_run, seconds, order_file, tests_csv))
    return candidates


def copy_run(source_run, dest_run, force, seconds, order_file, tests_csv):
    if dest_run.exists() or dest_run.is_symlink():
        if force:
            if dest_run.is_symlink() or dest_run.is_file():
                dest_run.unlink()
            else:
                shutil.rmtree(dest_run)
        else:
            return False
    dest_run.parent.mkdir(parents=True, exist_ok=True)
    if (source_run / "status").is_file() and (source_run / "wall_time.txt").is_file():
        try:
            dest_run.symlink_to(source_run, target_is_directory=True)
        except OSError:
            shutil.copytree(source_run, dest_run, symlinks=True)
        return True
    dest_run.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(order_file, dest_run / "order.txt")
    if tests_csv.is_file():
        shutil.copyfile(tests_csv, dest_run / "tests.csv")
    (dest_run / "status").write_text("PASS\n", encoding="utf-8")
    (dest_run / "wall_time.txt").write_text(f"0 {seconds:.6f}\n", encoding="utf-8")
    return True


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "random_run",
        "source_order_dir",
        "source_run_dir",
        "runtime_seconds",
        "status",
        "runtimeagent_run_dir",
        "runtimeagent_order_file",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(
        description="Import copied OTOG random run logs into runtimeagent's random baseline layout."
    )
    parser.add_argument("module_id")
    parser.add_argument("version")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--source", default="", help="Directory containing copied order_*/run_1 logs. Defaults to prev_runs/<module>.")
    parser.add_argument("--repeats", type=int, default=100)
    parser.add_argument("--force", action="store_true", help="Replace existing generated order_random_N aliases.")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    source_dir = Path(args.source).resolve() if args.source else root / "prev_runs" / args.module_id
    if not args.source and (source_dir / args.version).is_dir():
        source_dir = source_dir / args.version
    runs_dir = root / "runs" / args.module_id / args.version
    orders_dir = root / "orders" / args.module_id / args.version
    imported_dir = root / "results" / args.module_id / args.version / "imported_random"

    if not source_dir.is_dir():
        print(f"source directory not found: {source_dir}", file=sys.stderr)
        return 2

    runs = discover_runs(source_dir)
    if not runs:
        print(f"no importable PASS runs found under {source_dir}", file=sys.stderr)
        return 1

    selected = runs[: args.repeats]
    if len(selected) < args.repeats:
        print(f"warning: requested {args.repeats} run(s), found {len(selected)} importable PASS run(s)", file=sys.stderr)

    runs_dir.mkdir(parents=True, exist_ok=True)
    orders_dir.mkdir(parents=True, exist_ok=True)

    first_order = selected[0][3]
    test_list = runs_dir / "test_list.txt"
    if args.force or not test_list.exists() or test_list.stat().st_size == 0:
        shutil.copyfile(first_order, test_list)

    rows = []
    for idx, (source_order_dir, source_run, seconds, order_file, tests_csv) in enumerate(selected, start=1):
        dest_order = orders_dir / f"random_{idx}.txt"
        if args.force or not dest_order.exists() or dest_order.stat().st_size == 0:
            shutil.copyfile(order_file, dest_order)

        dest_run = runs_dir / f"order_random_{idx}" / "run_1"
        copied = copy_run(source_run, dest_run, args.force, seconds, order_file, tests_csv)
        source_marker = dest_run.parent / "imported_from.txt"
        if copied or args.force or not source_marker.exists():
            source_marker.write_text(f"{source_run}\n", encoding="utf-8")

        rows.append({
            "random_run": idx,
            "source_order_dir": source_order_dir,
            "source_run_dir": str(source_run),
            "runtime_seconds": f"{seconds:.6f}",
            "status": "PASS",
            "runtimeagent_run_dir": str(dest_run),
            "runtimeagent_order_file": str(dest_order),
        })

    best = min(rows, key=lambda row: float(row["runtime_seconds"]))
    write_csv(imported_dir / "imported_random_runs.csv", rows)
    write_csv(imported_dir / "imported_random_best.csv", [best])

    print(f"imported_pass_runs={len(rows)}")
    print(f"test_list={test_list}")
    print(f"orders_dir={orders_dir}")
    print(f"runs_dir={runs_dir}")
    print(f"best_random=run_{best['random_run']} {best['runtime_seconds']}s")
    print(f"summary_csv={imported_dir / 'imported_random_runs.csv'}")
    print(f"best_csv={imported_dir / 'imported_random_best.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
