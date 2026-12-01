"""Post-deploy smoke test of the five `dev` functions - issue #246, Task B.

After the deploy matrix and the build check (Task A), the `smoke` job sends every
sample in tests/smoke/ to the function that serves its service, using
tools/smoke_check.py --target. These tests pin that each sample reaches the
right function, that a missing or empty target stops the run before anything is
sent, and that the workflow cannot gain a sixth function without smoke testing it.
"""
import re
from pathlib import Path

import pytest
import yaml

from tools import smoke_check as smoke

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "deploy_aws_lambda.yml"
SAMPLES = smoke.load_samples(REPO / "tests" / "smoke")
FIVE = {
    "predict_category": "pred-cat",
    "generate_subject": "gen-sub",
    "generate_answer": "gen-ans",
    "emergency_contacts": "emr-con",
    "search_orgs": "more-org",
}


def _jobs():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def _smoke_step():
    steps = _jobs()["smoke"]["steps"]
    return next(s for s in steps if "smoke_check.py" in s.get("run", ""))


def _ok(function, event):
    return {"statusCode": 200, "body": '{"categories": [], "unmatched_skills": [], "subject": "s",'
            ' "answer": "a", "services": [], "organizations": []}'}, None


# --- routing -----------------------------------------------------------------

def test_each_sample_goes_to_the_function_for_its_service():
    sent = []
    results = smoke.run(FIVE, SAMPLES, lambda fn, ev: (sent.append(fn), _ok(fn, ev))[1])
    assert sent == [FIVE[s["service"]] for s in SAMPLES]
    assert all(not r["reasons"] for r in results)
    assert set(sent) == set(FIVE.values())   # every one of the five is invoked


def test_a_single_function_still_receives_every_sample():
    sent = []
    smoke.run("ai-app-test", SAMPLES, lambda fn, ev: (sent.append(fn), _ok(fn, ev))[1])
    assert sent == ["ai-app-test"] * len(SAMPLES)


def test_a_failure_names_the_sample_and_does_not_stop_the_others():
    def invoke(fn, ev):
        if fn == "gen-ans":
            return {"errorMessage": "No module named 'x'"}, "Unhandled"
        return _ok(fn, ev)
    results = smoke.run(FIVE, SAMPLES, invoke)
    failed = [r["file"] for r in results if r["reasons"]]
    assert failed == [s["file"] for s in SAMPLES if s["service"] == "generate_answer"]
    assert len(results) == len(SAMPLES)


@pytest.mark.parametrize("expected", [None, 503, 500])
def test_a_server_error_fails_even_when_the_sample_expects_it(expected):
    sample = {"name": "n", "service": "predict_category",
              "expect": {} if expected is None else {"status": expected}}
    assert smoke.check(sample, 503, {}) == ["status 503"]


# --- targets -----------------------------------------------------------------

def test_targets_parse_from_service_equals_function():
    assert smoke.parse_targets(["predict_category=arn:aws:lambda:x:1:function:a",
                                " Generate_Subject = b "]) == {
        "predict_category": "arn:aws:lambda:x:1:function:a", "generate_subject": "b"}


@pytest.mark.parametrize("spec, problem", [
    ("predict_category", "expected"),
    ("=fn", "expected"),
    ("predict_category=", "ARN secret empty"),
])
def test_a_malformed_or_empty_target_is_an_error(spec, problem):
    with pytest.raises(ValueError, match=problem):
        smoke.parse_targets([spec])


def test_a_service_given_twice_is_an_error():
    with pytest.raises(ValueError, match="twice"):
        smoke.parse_targets(["search_orgs=a", "search_orgs=b"])


def test_the_samples_and_the_five_targets_line_up():
    assert smoke.coverage_problems(SAMPLES, FIVE) == []


def test_a_sample_without_a_target_and_a_target_without_a_sample_are_reported():
    targets = dict(FIVE)
    del targets["search_orgs"]
    targets["suggest_skills"] = "x"
    problems = smoke.coverage_problems(SAMPLES, targets)
    assert any('no --target for service "search_orgs"' in p for p in problems)
    assert any('"suggest_skills" has no sample' in p for p in problems)


def _main(argv, monkeypatch):
    sent = []
    monkeypatch.setattr(smoke, "lambda_invoker",
                        lambda region: lambda fn, ev: (sent.append(fn), _ok(fn, ev))[1])
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return smoke.main(argv), sent


def test_main_with_all_five_targets_invokes_each_and_passes(monkeypatch):
    code, sent = _main(["--fixtures", str(REPO / "tests" / "smoke")]
                       + [arg for s, fn in FIVE.items() for arg in ("--target", f"{s}={fn}")], monkeypatch)
    assert code == 0 and set(sent) == set(FIVE.values())


@pytest.mark.parametrize("drop_or_blank", ["drop", "blank"])
def test_main_stops_before_sending_anything_when_a_target_is_missing_or_empty(drop_or_blank, monkeypatch):
    args = ["--fixtures", str(REPO / "tests" / "smoke")]
    for s, fn in FIVE.items():
        if s == "generate_answer":
            if drop_or_blank == "drop":
                continue
            fn = ""
        args += ["--target", f"{s}={fn}"]
    code, sent = _main(args, monkeypatch)
    assert code == 1 and sent == []


def test_function_and_target_cannot_both_be_given(monkeypatch):
    with pytest.raises(SystemExit):
        _main(["--function", "a", "--target", "predict_category=b"], monkeypatch)


# --- workflow wiring ---------------------------------------------------------

def test_every_deployed_function_is_also_smoke_tested():
    """Each ARN secret in the deploy matrix is passed to the smoke step as a --target."""
    jobs = _jobs()
    deployed = {row["arn_secret"] for row in jobs["deploy"]["strategy"]["matrix"]["include"]}
    step = _smoke_step()
    assert set(step["env"]) == deployed
    targeted = set(re.findall(r'--target "\w+=\$(\w+)"', step["run"]))
    assert targeted == deployed


def test_the_workflow_targets_cover_exactly_the_sampled_services():
    services = set(re.findall(r'--target "(\w+)=\$\w+"', _smoke_step()["run"]))
    assert services == {s["service"] for s in SAMPLES}


def test_smoke_runs_only_after_verify_has_passed():
    job = _jobs()["smoke"]
    needs = job["needs"] if isinstance(job["needs"], list) else [job["needs"]]
    assert "verify" in needs
    assert "needs.verify.result == 'success'" in job["if"]
