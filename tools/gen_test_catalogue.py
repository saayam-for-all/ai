"""Generate docs/testing/TEST_CATALOGUE.md from the test suite itself.

A catalogue maintained by hand goes stale the first time someone is in a hurry,
and a stale catalogue is worse than none: QA reads it, believes a behaviour is
covered, and stops looking. This reads the actual test files and the actual
pytest collection, so the document can only ever describe tests that exist.

    python tools/gen_test_catalogue.py

Run it after adding or renaming tests. CI checks that the committed file
matches what this produces.
"""
from __future__ import annotations

import ast
import collections
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
TESTS = REPO / "tests"
OUTPUT = REPO / "docs" / "testing" / "TEST_CATALOGUE.md"

KIND = {
    "unit": "Unit",
    "contract": "Contract",
    "dataset": "Dataset",
    "integration": "Integration",
}

# Which issue each file protects, and the code it exercises. Add a row here
# when you add a test file; the script fails if one is missing, so the mapping
# cannot silently rot.
FILE_META = {
    "test_normalize_apigateway_access_logs.py": ("#260", "scripts/normalize_apigateway_access_logs.py"),
    "test_endpoint_availability.py": ("#260", "scripts/endpoint_availability.py"),
    "test_router.py": ("#171", "lambda_function.lambda_handler"),
    "test_prompt_brand_name.py": ("#258", "config/all_prompts.py"),
    "test_response_contract.py": ("#146, #169, #170", "response envelopes"),
    "test_emergency_locale.py": ("#146", "services/emergency.py"),
    "test_emergency_dataset.py": ("#146", "services/emergency_numbers.json"),
    "test_generate_answer.py": ("#169", "generate_answer_handler"),
    "test_generate_answer_login.py": ("#169, #277", "generate_answer_handler, services/caller.py, initial answer and organization search caching"),
    "test_answer_cache.py": ("#277", "utils/answer_cache.py"),
    "test_org_search_cache.py": ("#277", "utils/org_search_cache.py"),
    "test_org_search_cache_integration.py": ("#277", "search_orgs_handler caching"),
    "test_request_db_schema.py": ("#169", "utils/request_db.py"),
    "test_answer_conversation.py": ("#183", "utils/__init__.py prompt assembly"),
    "test_import_blast_radius.py": ("#169, #171", "module-scope imports"),
    "test_org_search_contract.py": ("#170", "utils/search_orgs.py"),
    "test_client_imports.py": ("#154", "utils/client.py"),
    "test_classification_resilience.py": ("-", "services/classification_service.py"),
    "test_classification_deadline.py": (
        "#283",
        "predict_category request deadline and skip-after-timeout",
    ),
    "test_skill_suggestion.py": ("#216", "services/skill_suggestion_service.py"),
    "test_skill_eval_scoring.py": ("#216", "tools/skill_eval_scoring.py"),
    "test_skill_eval_dataset.py": ("#216", "docs/metrics/volunteer_skills_eval_set.json"),
    "test_classification_privacy.py": ("#216", "utils/model_fallback.py failover reasons, predict_category 500"),
    "test_subject_generator.py": ("-", "utils/subject_generator.py"),
    "test_emergency_s3_reader.py": ("#334", "services/emergency.py S3 reader"),
    "test_emergency_logging.py": ("#146", "services/emergency.py logging"),
    "test_emergency_location_fields.py": ("#146, webapp#1959", "location_source, display_location"),
    "test_token_usage.py": ("#159", "utils/token_usage.py"),
     "test_model_fallback.py": ("#193", "utils/model_fallback.py"),
    "test_induced_failure_drills.py": ("#195", "provider outages across the four GenAI handlers"),
    "test_busy_response.py": ("#277", "AI_BUSY response from every service"),
    "test_token_budget.py": ("#277", "Groq token budget from rate-limit headers"),
    "test_prompt_prefix.py": ("#277", "stable prompt prefix for Groq prompt caching"),
    "test_client_factory.py": ("#193", "utils/client.py create_chat_model"),
    "test_prompt_emergency_numbers.py": ("#258", "config/all_prompts.py answer prompts"),
    "test_gardening_category.py": ("#217", "services/classification_service.py"),
    "test_lambda_session_memory.py": ("#197", "generate_answer_handler session memory"),
    "test_answer_memory.py": ("#197", "utils/__init__.py memory_context"),
    "test_session_sqlite.py": ("#197", "services/sqlite_memory_store.py"),
    "test_session_memory_privacy.py": ("#197", "services/session_memory.py redaction"),
    "test_session_memory_corrections.py": ("#197", "services/session_memory.py corrections"),
    "test_memory_validation.py": ("#197", "services/memory_validation.py"),
    "test_memory_summarizer.py": ("#197", "services/memory_summarizer.py"),
    "test_memory_controls.py": ("#197", "local_memory_controls_handler"),
    "test_memory_integration.py": ("#197", "session_memory + SQLite store"),
    "test_provider_key_settings.py": ("#252", "utils/client.py key names"),
    "test_smoke_tool.py": ("#252", "tools/smoke_check.py, tests/smoke/"),
    "test_lazy_provider_keys.py": ("#237", "utils/client.py key loading"),
    "test_webapp_chat_contract.py": ("#219", "generate_answer_handler webapp payloads"),
    "test_search_service.py": ("#273", "services/search_service.py"),
    "test_id_handling.py": ("#273", "services/id_handling.py"),
    "test_text_scrubber.py": ("#273", "services/text_scrubber.py"),
    "test_category_synonyms.py": ("#273", "config/category_synonyms/"),
    "test_search_ranking.py": ("#273", "services/search_ranking.py"),
    "test_search_text.py": ("#273", "services/search_text.py"),
    "test_search_categories.py": ("#273", "services/search_categories.py"),
    "test_question_words.py": ("#273", "config/question_words.json"),
    "test_crisis_words.py": ("#273", "services/crisis_words.py"),
    "test_search_store.py": ("#273", "services/search_store.py"),
    "test_navbar_search.py": ("#273", "services/navbar_search.py"),
    "test_cognito_token.py": ("#273", "services/cognito_token.py"),
    "test_navbar_search_eval_set.py": ("#273", "docs/metrics/navbar_search_eval/"),
    "test_grounded_orgs.py": ("#197", "utils/grounded_orgs.py"),
    "test_prompt_config.py": ("#160", "config/all_prompts.py, utils/prompts.py, utils/prompts_no_hallucination_reviewed.py",),
    "test_taxonomy_config.py": ("#160", "config/category_with_desc.json, utils/predict_category_list.py, services/classification_service.py",),
    "test_cold_start_imports.py": ("#322", "lambda_function.py cold start imports"),
    "test_handler_result_log.py": ("#386", "lambda_function.py HANDLER_RESULT log line"),
    "test_elderly_context.py": ("#321", "utils/routing_for_categories.py"),
}

HEADER = """# Test catalogue

**Generated from the suite by `tools/gen_test_catalogue.py`. Do not edit by
hand.** A catalogue maintained separately from the tests goes stale, and a
stale catalogue is worse than none, because it is believed.

This is the document to read when deciding whether a behaviour is adequately
covered. Each row names the behaviour a test protects, not merely what it
calls.

## Test kinds

| Kind | Meaning | Trust it for |
| --- | --- | --- |
| **Unit** | One function, collaborators mocked, no I/O. | Internal logic: fallback selection, field normalisation. |
| **Contract** | The shape of what crosses a boundary - the Lambda event in, the JSON envelope out. | Whether the web client will break. **These mirror what the browser actually sees, so trust these most.** |
| **Dataset** | Assertions over shipped data files. | Data quality, independent of code. |
| **Integration** | Several modules together, still hermetic. | Wiring, and blast radius between services. |

No test in the default run touches the network: `tests/conftest.py` fails any
unmarked test that opens a URL. Anything that genuinely needs the network must
be marked `needs_network`, which is excluded from the default run and from CI.
"""


def summarise(doc: str | None, fallback: str) -> str:
    if doc:
        first = " ".join(doc.strip().split("\n\n")[0].split())
        return first.rstrip(".") + "."
    return fallback.replace("test_", "").replace("_", " ").capitalize() + "."


def collected_counts() -> collections.Counter:
    """Ask pytest what it actually collects, including parametrised cases."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--collect-only", "--no-header"],
        capture_output=True, text=True, cwd=REPO,
    )
    counts: collections.Counter = collections.Counter()
    for line in result.stdout.splitlines():
        line = line.strip()
        if "::" in line and line.startswith("tests"):
            counts[pathlib.Path(line.split("::")[0]).name] += 1
    if not counts:
        raise SystemExit("pytest collected nothing:\n" + result.stdout + result.stderr)
    return counts


def main() -> int:
    counts = collected_counts()
    rows = []
    for path in sorted(TESTS.glob("test_*.py")):
        if path.name not in FILE_META:
            raise SystemExit(
                f"{path.name} has no entry in FILE_META in {__file__}. Add one so "
                "the catalogue records which issue it protects."
            )
        tree = ast.parse(path.read_text(encoding="utf-8"))
        mark = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "pytestmark":
                mark = ast.unparse(node.value).split(".")[-1]
        issue, covers = FILE_META[path.name]
        fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
        rows.append({
            "name": path.name,
            "kind": KIND.get(mark, mark or "-"),
            "issue": issue,
            "covers": covers,
            "cases": counts.get(path.name, 0),
            "fns": fns,
            "summary": summarise(ast.get_docstring(tree), path.stem),
        })

    out = [HEADER, "## Files", "",
           "| File | Kind | Issue | Covers | Tests |",
           "| --- | --- | --- | --- | ---: |"]
    total = 0
    for r in rows:
        total += r["cases"]
        out.append(f"| [`tests/{r['name']}`](../../tests/{r['name']}) | {r['kind']} | "
                   f"{r['issue']} | `{r['covers']}` | {r['cases']} |")
    out += [f"| | | | **Total** | **{total}** |", "", "## Every test", ""]

    for r in rows:
        out += [f"### `{r['name']}`", "",
                f"*{r['kind']} · issue {r['issue']} · {r['cases']} tests*", "",
                r["summary"], "",
                "| Test | Behaviour it protects |", "| --- | --- |"]
        for fn in r["fns"]:
            out.append(f"| `{fn.name}` | {summarise(ast.get_docstring(fn), fn.name)} |")
        if r["cases"] > len(r["fns"]):
            out += ["", f"> {len(r['fns'])} test functions expand to {r['cases']} "
                        "cases through parametrisation."]
        out.append("")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(REPO)} - {total} tests across {len(rows)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
