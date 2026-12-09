import sys
from collections import Counter


def read_tests(path):
    with open(path, encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip()]


def main():
    if len(sys.argv) != 3:
        print(f"usage: {sys.argv[0]} <test_list> <order_file>", file=sys.stderr)
        sys.exit(2)

    expected = read_tests(sys.argv[1])
    order = read_tests(sys.argv[2])

    if Counter(expected) != Counter(order):
        print("order does not contain every test exactly once", file=sys.stderr)
        sys.exit(1)

    closed_classes = set()
    current_class = None
    for test in order:
        class_name = test.rsplit("#", 1)[0]
        if class_name == current_class:
            continue
        if class_name in closed_classes:
            print(f"class is interleaved: {class_name}", file=sys.stderr)
            sys.exit(1)
        if current_class is not None:
            closed_classes.add(current_class)
        current_class = class_name


if __name__ == "__main__":
    main()
