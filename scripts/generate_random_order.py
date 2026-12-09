import random
import sys
from collections import OrderedDict


def main():
    if len(sys.argv) not in (3, 4):
        print(f"usage: {sys.argv[0]} <test_list> <out_order> [seed]", file=sys.stderr)
        sys.exit(2)

    test_list, out_order = sys.argv[1], sys.argv[2]
    rng = random.Random(sys.argv[3]) if len(sys.argv) == 4 else random.Random()
    by_class = OrderedDict()

    with open(test_list, "r", encoding="utf-8") as handle:
        for line in handle:
            test = line.strip()
            if not test:
                continue
            class_name, method = test.rsplit("#", 1)
            by_class.setdefault(class_name, []).append(method)

    classes = list(by_class)
    rng.shuffle(classes)

    with open(out_order, "w", encoding="utf-8") as handle:
        for class_name in classes:
            methods = list(by_class[class_name])
            rng.shuffle(methods)
            for method in methods:
                handle.write(f"{class_name}#{method}\n")


if __name__ == "__main__":
    main()
