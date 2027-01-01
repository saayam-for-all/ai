"""Print every leaf category with its id and hierarchy (#376).

Usage, from the project root:
    python tools/list_leaves.py

Copy the ids you need into the expected column of queries.csv.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.predict_category_list import (
    get_category_hierarchy,
    get_direct_children,
    get_top_level_categories,
    help_categories,
)


def main():
    top = set(get_top_level_categories())
    ids = sorted(help_categories, key=lambda c: [int(p) for p in c.split(".")])
    for category_id in ids:
        if category_id not in top and not get_direct_children(category_id):
            print(category_id, "|", get_category_hierarchy(category_id))


if __name__ == "__main__":
    main()