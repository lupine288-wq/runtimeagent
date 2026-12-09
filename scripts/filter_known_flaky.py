import csv
import sys


def idoft_name_to_order_name(name):
    class_name, method = name.rsplit(".", 1)
    return f"{class_name}#{method}"


def main():
    if len(sys.argv) != 4:
        print(f"usage: {sys.argv[0]} <slug> <test_list> <idoft_csv>", file=sys.stderr)
        sys.exit(2)

    slug, test_list, idoft_csv = sys.argv[1], sys.argv[2], sys.argv[3]
    project_url = f"https://github.com/{slug}"
    flaky = set()

    with open(idoft_csv, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("Project URL") != project_url:
                continue
            name = row.get("Fully-Qualified Test Name (packageName.ClassName.methodName)", "")
            if "." in name:
                flaky.add(idoft_name_to_order_name(name))

    with open(test_list, encoding="utf-8") as handle:
        tests = [line.strip() for line in handle if line.strip()]

    filtered = [test for test in tests if test not in flaky]
    if filtered != tests:
        with open(test_list, "w", encoding="utf-8") as handle:
            for test in filtered:
                handle.write(test + "\n")

    print(f"{len(tests) - len(filtered)} flaky test(s) removed")


if __name__ == "__main__":
    main()
