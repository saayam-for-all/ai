"""Say why each query did or did not get a rules answer (#376).

Usage, from the project root:
    python tools/explain_rules.py queries_realistic.csv

Free to run: it never calls a model. For every query it prints the first
reason the rules said no, and the top categories with their scores.
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import classification_service as cs
from services.search_categories import to_help_categories
from utils.predict_category_list import (
    get_direct_children,
    get_top_level_categories,
    help_categories,
)


def setting(*names, default=None):
    for name in names:
        if hasattr(cs, name):
            return getattr(cs, name)
    return default


MAX_WORDS = setting("RULES_MAX_WORDS", "rules_max_words", default=12)
MIN_SCORE = setting("RULES_MIN_SCORE", "rules_min_score", default=1.0)
MIN_MARGIN = setting("RULES_MIN_MARGIN", "rules_min_margin", default=0.25)


def reason(text):
    words = len(text.split())
    if words > MAX_WORDS:
        return f"too long ({words} words, limit {MAX_WORDS})", None
    if cs.is_elderly_context(text):
        return "elderly request", None
    plan = to_help_categories(text)
    if plan.guessed:
        return "spelling was guessed", plan
    if not plan.categories:
        return "no category matched", plan
    top = plan.categories[0]
    if top not in help_categories or top in get_top_level_categories() or get_direct_children(top):
        return f"top pick {top} is not a leaf", plan
    if top.split(".")[0] == "6":
        return f"top pick {top} is in category 6", plan
    top_score = plan.scores.get(top, 0.0)
    if top_score < MIN_SCORE:
        return f"top score {top_score} is below {MIN_SCORE}", plan
    rivals = [c for c in plan.categories[1:]
              if not (c.startswith(top + ".") or top.startswith(c + "."))]
    if rivals and top_score - plan.scores.get(rivals[0], 0.0) < MIN_MARGIN:
        return f"close rival {rivals[0]} (score {plan.scores.get(rivals[0])})", plan
    return "RULES ANSWER", plan


def main():
    with open(sys.argv[1], encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        query = (row.get("query") or "").strip()
        if not query:
            continue
        why, plan = reason(query)
        print(f"- {query}")
        print(f"    {why}")
        if plan is not None and plan.categories:
            top = ", ".join(f"{c}={plan.scores[c]}" for c in plan.categories[:3])
            print(f"    top categories: {top}")


if __name__ == "__main__":
    main()