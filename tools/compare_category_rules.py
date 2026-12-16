"""Compare rule answers with model answers for Predict Category (#376).

Usage, from the project root:
    python tools/compare_category_rules.py queries.csv
    python tools/compare_category_rules.py queries.csv --model --max-queries 10
    python tools/compare_category_rules.py queries.csv --model --skip 10 --max-queries 10

queries.csv has a header row with these columns: query, expected
(expected is optional, a category id like 4.3.1).

Model calls are off unless you pass --model. Only queries where the rules
gave an answer are sent to the model.
  --max-queries  how many such queries to send (each uses about 2 to 3 calls)
  --skip         skip the first N rule hits, to continue after an earlier batch
  --delay        seconds to wait after each model query, so the free plan
                 limit of 10 requests a minute per model is not exceeded
"""
import argparse
import csv
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.classification_service import GroqClassificationService


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path")
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--max-queries", type=int, default=10)
    parser.add_argument("--skip", type=int, default=0)
    parser.add_argument("--delay", type=float, default=20)
    parser.add_argument("--out", default="rules_comparison.csv")
    args = parser.parse_args()

    service = GroqClassificationService()
    os.environ["category_rules_enabled"] = "true"

    with open(args.csv_path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("The queries file has no rows.")
        return

    results = []
    hits_seen = 0
    model_queries = 0
    model_calls_used = 0
    model_failures = 0
    for row in rows:
        query = (row.get("query") or "").strip()
        expected = (row.get("expected") or "").strip()
        if not query:
            continue

        ruled = service._try_rules(query)
        rule_cat = ruled[0]["category_number"] if ruled else ""
        if rule_cat:
            hits_seen += 1

        model_cat = ""
        model_note = ""
        model_all = []
        wants_model = (
            args.model
            and rule_cat
            and hits_seen > args.skip
            and model_queries < args.max_queries
        )
        if wants_model:
            model_queries += 1
            os.environ["category_rules_enabled"] = "false"
            try:
                found, usage = service.predict_categories(query)
                model_cat = found[0]["category_number"] if found else ""
                model_all = [r["category_number"] for r in found]
                model_calls_used += usage["total_calls"]
                if not found:
                    model_note = "model gave no answer (busy or empty)"
                    model_failures += 1
            except Exception as exc:
                model_failures += 1
                model_note = f"model failed: {type(exc).__name__}"
            finally:
                os.environ["category_rules_enabled"] = "true"
            time.sleep(args.delay)

        results.append({
            "query": query,
            "expected": expected,
            "rules": rule_cat,
            "model": model_cat,
            "model_top3": " ".join(model_all),
            "rules_correct": (rule_cat == expected) if (rule_cat and expected) else "",
            "model_correct": (model_cat == expected) if (model_cat and expected) else "",
            "agree": (rule_cat == model_cat) if (rule_cat and model_cat) else "",
            "note": model_note,
        })

    if not results:
        print("No usable queries found.")
        return

    with open(args.out, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    total = len(results)
    hits = [r for r in results if r["rules"]]
    print()
    print(f"queries: {total}")
    print(f"rule hits (model skipped): {len(hits)} ({len(hits) / total:.0%})")

    graded = [r for r in hits if r["expected"]]
    if graded:
        right = sum(1 for r in graded if r["rules_correct"] is True)
        print(f"rules correct on hits with a known answer: {right}/{len(graded)}")
        for r in graded:
            if r["rules_correct"] is False:
                print(f"  rules wrong: '{r['query']}' gave {r['rules']}, expected {r['expected']}")

    both = [r for r in hits if r["model"]]
    if both:
        same = sum(1 for r in both if r["agree"] is True)
        print(f"rules and model agree: {same}/{len(both)}")
        for r in both:
            if r["agree"] is False:
                print(f"  disagree: '{r['query']}' rules {r['rules']}, model {r['model']}")
        model_graded = [r for r in both if r["expected"]]
        if model_graded:
            m_right = sum(1 for r in model_graded if r["model_correct"] is True)
            r_right = sum(1 for r in model_graded if r["rules_correct"] is True)
            print(f"on the same rows: rules {r_right}/{len(model_graded)}, "
                  f"model {m_right}/{len(model_graded)}")
        avg_calls = model_calls_used / len(both)
        print(f"model calls used: {model_calls_used} (about {avg_calls:.1f} per query)")
        print(f"estimated model calls saved on this file: {avg_calls * len(hits):.0f}")
    elif hits:
        print("estimated model calls saved: run with --model to measure the "
              "calls per query (about 2 is typical)")
    if model_failures:
        print(f"model failures: {model_failures} (see the note column)")
        for r in results:
            if r["note"]:
                print(f"  failed: '{r['query']}'")
    print(f"details saved to {args.out}")


if __name__ == "__main__":
    main()