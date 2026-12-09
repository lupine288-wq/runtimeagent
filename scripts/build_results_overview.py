import csv
import os
import re
import sys


FIELDS = [
    "agent",
    "module_id",
    "version",
    "mode",
    "session",
    "random_best_runtime",
    "mode_best_runtime",
    "best",
    "summary_csv",
]


def read_one(path):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return None
    row = rows[0]
    random_seconds = row.get("random_best_seconds", "")
    mode_seconds = row.get("agent_best_seconds", "")
    best = ""
    try:
        random_value = float(random_seconds)
        mode_value = float(mode_seconds)
        if mode_value < random_value:
            best = "mode"
        elif random_value < mode_value:
            best = "random"
        else:
            best = "tie"
    except ValueError:
        pass

    mode = row.get("agent_mode", "")
    if not mode:
        match = re.search(r"_mode(\d+)_summary\.csv$", os.path.basename(path))
        mode = match.group(1) if match else "1"

    session = ""
    marker = f"{os.sep}mode{mode}{os.sep}"
    if marker in path:
        session = path.split(marker, 1)[1].split(os.sep, 1)[0]

    return {
        "agent": row.get("agent", ""),
        "module_id": row.get("module_id", ""),
        "version": row.get("version", ""),
        "mode": mode,
        "session": session,
        "random_best_runtime": random_seconds,
        "mode_best_runtime": mode_seconds,
        "best": best,
        "summary_csv": path,
    }


def main():
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} <runtimeagent_root>", file=sys.stderr)
        sys.exit(2)
    root = sys.argv[1]
    results_dir = os.path.join(root, "results")
    rows = []
    for dirpath, _dirnames, filenames in os.walk(results_dir):
        for name in filenames:
            if name == "results_overview.csv":
                continue
            if name == "summary.csv" or name.endswith("_summary.csv"):
                row = read_one(os.path.join(dirpath, name))
                if row:
                    rows.append(row)
    rows.sort(key=lambda row: (row["module_id"], row["version"], row["agent"], row["mode"], row["session"], row["summary_csv"]))

    out = os.path.join(results_dir, "results_overview.csv")
    os.makedirs(results_dir, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(out)


if __name__ == "__main__":
    main()
