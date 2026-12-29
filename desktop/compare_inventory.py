"""Compare trusted local and CI inventories without exposing build-machine paths."""
import argparse
from collections import Counter
import json
from pathlib import Path


def compare(local, ci):
    def changes(left, right):
        return {
            "local_only": sorted(left - right),
            "ci_only": sorted(right - left),
        }

    def owners(report, other):
        return dict(sorted(Counter(
            report["attribution"][name] for name in report["files"]
            if name not in other["files"]
        ).items()))

    a, b = local["components"], ci["components"]
    return {
        "components": changes(a.keys(), b.keys()),
        "different_declarations": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
        "pending": changes(local["review_keys"].keys(), ci["review_keys"].keys()),
        "only_local_files_by_owner": owners(local, ci),
        "only_ci_files_by_owner": owners(ci, local),
        "changed_files_by_owner": dict(sorted(Counter(
            ci["attribution"][name] for name in local["files"].keys() & ci["files"].keys()
            if local["files"][name] != ci["files"][name]
        ).items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local", type=Path)
    parser.add_argument("ci", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(args.local.read_bytes()), json.loads(args.ci.read_bytes())),
                     indent=2))
