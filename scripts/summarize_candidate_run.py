import csv
import os
import sys
import xml.etree.ElementTree as ET


def read_wall_seconds(run_dir):
    path = os.path.join(run_dir, "wall_time.txt")
    try:
        with open(path, encoding="utf-8") as handle:
            start, end = handle.read().strip().split()[:2]
        return float(end) - float(start)
    except Exception:
        return None


def read_status(run_dir):
    path = os.path.join(run_dir, "status")
    if not os.path.exists(path):
        return "NOT_RUN"
    with open(path, encoding="utf-8") as handle:
        return handle.readline().strip()


def read_order(run_dir):
    path = os.path.join(run_dir, "order.txt")
    order = {}
    if not os.path.exists(path):
        return order
    with open(path, encoding="utf-8") as handle:
        for index, line in enumerate(handle, start=1):
            test_id = line.strip()
            if test_id and test_id not in order:
                order[test_id] = index
    return order


def testcase_rows(run_dir):
    reports_dir = os.path.join(run_dir, "surefire-reports")
    order = read_order(run_dir)
    rows = []
    if not os.path.isdir(reports_dir):
        return rows

    for name in sorted(os.listdir(reports_dir)):
        if not name.startswith("TEST-") or not name.endswith(".xml"):
            continue
        path = os.path.join(reports_dir, name)
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            class_name = case.attrib.get("classname", "")
            test_name = case.attrib.get("name", "")
            test_id = f"{class_name}#{test_name}"
            rows.append({
                "order_index": order.get(test_id, ""),
                "test_id": test_id,
                "class_name": class_name,
                "test_name": test_name,
                "seconds": case.attrib.get("time", ""),
            })

    def sort_key(row):
        value = row["order_index"]
        return (0, int(value)) if value else (1, row["test_id"])

    return sorted(rows, key=sort_key)


def write_csv(path, fieldnames, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def update_session_index(path, row):
    rows = []
    fieldnames = [
        "label",
        "status",
        "wall_seconds",
        "run_dir",
        "order_file",
        "test_times_csv",
    ]
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    rows = [old for old in rows if old.get("label") != row["label"]]
    rows.append(row)
    write_csv(path, fieldnames, rows)


def main():
    if len(sys.argv) != 4:
        print("usage: summarize_candidate_run.py <run_dir> <label> <feedback_dir>", file=sys.stderr)
        sys.exit(2)

    run_dir, label, feedback_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(feedback_dir, exist_ok=True)

    test_times_csv = os.path.join(feedback_dir, f"{label}_test_times.csv")
    rows = testcase_rows(run_dir)
    write_csv(
        test_times_csv,
        ["order_index", "test_id", "class_name", "test_name", "seconds"],
        rows,
    )

    wall_seconds = read_wall_seconds(run_dir)
    summary_row = {
        "label": label,
        "status": read_status(run_dir),
        "wall_seconds": "" if wall_seconds is None else f"{wall_seconds:.6f}",
        "run_dir": run_dir,
        "order_file": os.path.join(run_dir, "order.txt"),
        "test_times_csv": test_times_csv,
    }
    write_csv(
        os.path.join(feedback_dir, f"{label}_summary.csv"),
        list(summary_row.keys()),
        [summary_row],
    )
    update_session_index(os.path.join(feedback_dir, "session_candidates.csv"), summary_row)


if __name__ == "__main__":
    main()
