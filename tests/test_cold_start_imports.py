"""What a cold start loads (#322).

All five functions share lambda_function.py, so whatever it imports at module
scope is paid for on every cold start, and the 128 MB functions run close to
their memory limit. These tests pin the fix: importing the module loads no
LangChain and no provider SDK, and Generate Subject and Predict Category answer
a request without loading LangChain at all.

Each check runs in a fresh interpreter. Other tests in this run import
LangChain, so `sys.modules` in the pytest process says nothing about what a
cold start loads.

The subprocesses are hermetic: SSM is replaced by a fake key, and the Groq SDK's
`create` returns a canned completion, so no network or AWS call is made. The
real client is still built, which is the cold path being measured.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.slow]

REPO_ROOT = Path(__file__).resolve().parents[1]

LANGCHAIN = ("langchain", "langchain_core", "langchain_groq", "langchain_google_genai")
GEMINI_SDK = ("google.genai",)
PROVIDER_SDKS = ("groq",) + GEMINI_SDK

# Installed before any service is imported: a fake key instead of SSM, and a
# canned completion instead of a call to Groq. Predict Category asks for JSON
# (`response_format`). It treats an empty ranking as no answer, so the fake
# names 0.0.0.0.0, the one top-level category with no children: the walk ends
# after a single level with a real result.
_FAKE_GROQ = """
from types import SimpleNamespace

import groq.resources.chat.completions as completions
import utils.client as client

client._load_keys = lambda: ("gsk_fake_key_for_tests", None)

_RANKING = '{"categories": [{"category": "0.0.0.0.0", "confidence": 0.9}]}'


def _create(self, **kwargs):
    content = _RANKING if "response_format" in kwargs else "Rent Help"
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2, total_tokens=12),
    )


completions.Completions.create = _create
"""

# Printed last, after whatever the service logged, so it can be found.
_REPORT = """
import json as _json
import sys as _sys

print("RESULT " + _json.dumps({"modules": sorted(_sys.modules), "response": response}))
"""


def _run(body: str, fake_groq: bool = True) -> dict:
    """Run `body` in a fresh interpreter; it must assign `response`."""
    code = (_FAKE_GROQ if fake_groq else "") + body + _REPORT
    env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
    done = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    (line,) = [l for l in done.stdout.splitlines() if l.startswith("RESULT ")]
    return json.loads(line[len("RESULT "):])


def _loaded(modules: list[str], packages: tuple[str, ...]) -> list[str]:
    """The packages in `packages` that appear in `modules`, submodules included."""
    return sorted(
        p for p in packages if any(m == p or m.startswith(p + ".") for m in modules)
    )


def test_importing_lambda_function_loads_no_langchain_and_no_provider_sdk():
    """Init is shared by all five functions, so it must stay this light."""
    result = _run("import lambda_function\nresponse = None\n", fake_groq=False)

    assert _loaded(result["modules"], LANGCHAIN) == []
    assert _loaded(result["modules"], PROVIDER_SDKS) == [], (
        "provider SDKs load on first use (#237), not at Init"
    )


def test_generate_subject_answers_without_langchain_or_gemini():
    result = _run(
        "import json\n"
        "import lambda_function\n"
        "body = {'description': 'I need help paying rent this month'}\n"
        "response = lambda_function.generate_subject_handler({'body': json.dumps(body)}, None)\n"
    )

    assert result["response"]["statusCode"] == 200
    assert result["response"]["body"]["subject"] == "Rent Help", "Groq answered"
    assert _loaded(result["modules"], LANGCHAIN) == []
    assert _loaded(result["modules"], GEMINI_SDK) == [], (
        "Generate Subject is Groq only; the Gemini SDK must not load"
    )


def test_predict_category_answers_without_langchain():
    result = _run(
        "import json\n"
        "import lambda_function\n"
        "body = {'description': 'I need help paying rent this month'}\n"
        "response = lambda_function.predict_category_handler({'body': json.dumps(body)}, None)\n"
    )

    assert result["response"]["statusCode"] == 200
    categories = result["response"]["body"]["categories"]
    assert [c["category_number"] for c in categories] == ["0.0.0.0.0"], "Groq answered"
    assert _loaded(result["modules"], LANGCHAIN) == []
