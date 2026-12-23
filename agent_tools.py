"""Mission 4: let the model call a tool instead of remembering emergency numbers.

Three layers, each one distrusts the one above it:
  1. lookup_emergency_number()  reads the shipped dataset, never calls a model,
                                never raises, returns a string or None.
  2. validate_arguments()       checks what the MODEL sent before anything runs.
  3. ask_with_tool()            the hand-written loop: question -> tool call ->
                                validate -> run -> tool message -> answer.

The key is read from .env (GROQ_API_KEY). It is never written in this file.
Run `python agent_tools.py` to compare the tool path with asking directly.
"""
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "services" / "emergency_numbers.json"
# The model name lives in settings, not only in code (that was the Mission 3 lesson).
DEFAULT_MODEL = "openai/gpt-oss-20b"

# The services the dataset models. Anything else (poison_control) has no row.
SERVICES = (
    "general_emergency", "police", "ambulance", "fire", "coastguard",
    "disaster_management", "gas_leak", "gendarmerie", "traffic_police",
    "suicide_helpline", "child_helpline", "women_helpline",
    "general_emergency_alternate",
)

TOOL_SCHEMA = {
    "name": "lookup_emergency_number",
    "description": (
        "Look up the phone number to dial for one emergency service in one country, "
        "from a fixed, verified dataset. Call this whenever the user asks what number "
        "to dial for the police, an ambulance, the fire brigade or a similar service. "
        "Never answer such a question from memory. The result is the number as text, "
        "or a not-found message. If it is not found, tell the user you do not have "
        "that number. Do not guess."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "country": {
                "type": "string",
                "description": ("Two-letter ISO 3166-1 alpha-2 country code in capitals, "
                                "for example JP for Japan, US for the United States, "
                                "DE for Germany. Not the country name."),
            },
            "service": {
                "type": "string",
                # No "enum" on purpose. An enum forces the model to pick SOME listed
                # service when the user asks for one we do not have (poison control),
                # which can return the wrong service's number. Our validator rejects it.
                "description": ("Which emergency service to look up. One of: "
                                + ", ".join(SERVICES) + ". If the user asks for a "
                                "service not in this list, do not call the tool."),
            },
        },
        "required": ["country", "service"],
    },
}

_ISO_ALPHA2 = re.compile(r"[A-Z]{2}")
_cache = {}


def _data():
    """The dataset, read once. If it cannot be read, an empty dict: no answer, no crash."""
    if "data" not in _cache:
        try:
            _cache["data"] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(_cache["data"], dict):
            _cache["data"] = {}
    return _cache["data"]


# ---------------------------------------------------------------- layer 1: the function

def lookup_emergency_number(country, service):
    """The number to dial, as a string, or None. Never raises, never guesses.

    None covers every case where we have no verified answer: a bad or invented
    country code, a service we do not model, a country without that service.
    It never answers with a different service's number (that was issue #146).
    """
    try:
        if not isinstance(country, str) or not isinstance(service, str):
            return None
        code = country.strip().upper()
        wanted = service.strip().lower()
        if not _ISO_ALPHA2.fullmatch(code) or wanted not in SERVICES:
            return None
        entry = _data().get(code)
        if not isinstance(entry, dict):
            return None
        number = (entry.get("default") or {}).get(wanted)
        if isinstance(number, str) and number.strip():
            return number.strip()
        return None
    except Exception:
        return None


# ---------------------------------------------------------------- layer 2: validation

def validate_arguments(args):
    """Check model-supplied arguments. Returns (clean_args, None) or (None, why)."""
    if not isinstance(args, dict):
        return None, "arguments must be a JSON object"
    country, service = args.get("country"), args.get("service")
    if not isinstance(country, str) or not isinstance(service, str):
        return None, "country and service are both required and must be strings"
    code = country.strip().upper()
    if not _ISO_ALPHA2.fullmatch(code):
        return None, f"country must be a two-letter ISO alpha-2 code like JP, got {country[:40]!r}"
    if code not in _data():
        return None, f"{code} is not a country code in the dataset"
    wanted = service.strip().lower()
    if wanted not in SERVICES:
        return None, f"service must be one of {', '.join(SERVICES)}"
    return {"country": code, "service": wanted}, None


# ---------------------------------------------------------------- layer 3: the loop

def _client():
    from dotenv import dotenv_values
    from groq import Groq
    key = os.getenv("GROQ_API_KEY") or dotenv_values(ROOT / ".env").get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set. Put it in .env")
    return Groq(api_key=key)


def _model():
    return os.getenv("GROQ_MODEL", DEFAULT_MODEL)


SYSTEM = ("You answer questions about emergency phone numbers. Use the tool for every "
          "number. State only numbers the tool returned in this conversation. Do not add "
          "numbers for other services from memory. If the tool finds nothing, say so. "
          "If the place is not a real country, say so. Never swap in a similar-looking "
          "country code.")


def _chat(client, messages, tools=None):
    kwargs = dict(model=_model(), messages=messages, temperature=0, max_tokens=600)
    if "gpt-oss" in kwargs["model"]:
        kwargs["reasoning_effort"] = "low"
    if tools:
        kwargs.update(tools=tools, tool_choice="auto")
    return client.chat.completions.create(**kwargs)


def ask_with_tool(question, max_rounds=3):
    """Run the loop by hand. Returns answer, tokens, seconds and what the tool did."""
    client = _client()
    tools = [{"type": "function", "function": TOOL_SCHEMA}]
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    tokens, calls, results = 0, [], []
    started = time.perf_counter()
    for _ in range(max_rounds):
        resp = _chat(client, messages, tools)
        tokens += resp.usage.total_tokens
        msg = resp.choices[0].message
        if not msg.tool_calls:
            answer = (msg.content or "").strip()
            return {"answer": answer, "tokens": tokens, "seconds": time.perf_counter() - started,
                    "calls": calls, "ungrounded_numbers": ungrounded_numbers(answer, results)}
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [{"id": t.id, "type": "function",
                                         "function": {"name": t.function.name,
                                                      "arguments": t.function.arguments}}
                                        for t in msg.tool_calls]})
        for t in msg.tool_calls:
            content = _run_tool_call(t, calls, results)
            messages.append({"role": "tool", "tool_call_id": t.id, "content": content})
    return {"answer": "", "tokens": tokens, "seconds": time.perf_counter() - started,
            "calls": calls, "ungrounded_numbers": [], "error": "too many tool rounds"}


def _run_tool_call(call, calls, results):
    """Validate first. Only clean arguments ever reach the function."""
    if call.function.name != TOOL_SCHEMA["name"]:
        calls.append({"args": None, "outcome": "unknown tool"})
        return json.dumps({"error": f"no such tool: {call.function.name[:40]}"})
    try:
        raw = json.loads(call.function.arguments or "{}")
    except (json.JSONDecodeError, TypeError):
        raw = None
    clean, why = validate_arguments(raw)
    if why:
        calls.append({"args": raw, "outcome": f"rejected: {why}"})
        return json.dumps({"error": why})
    number = lookup_emergency_number(**clean)
    calls.append({"args": clean, "outcome": number or "not found"})
    if number is None:
        return json.dumps({**clean, "number": None, "note": "not in the dataset; do not guess"})
    results.append(number)
    return json.dumps({**clean, "number": number})


def ungrounded_numbers(answer, tool_results):
    """Numbers in the answer that no tool call returned. The Japan police problem.

    Grounding the lookup does not ground the answer: the model can add a second,
    wrong number beside the right one. This check does not decide who is right.
    It only says: the model wrote a number the tool never gave it.
    """
    allowed = {re.sub(r"\D", "", r) for r in tool_results}
    found = {re.sub(r"\D", "", n) for n in re.findall(r"\d[\d\- ]{1,}\d", answer or "")}
    return sorted(n for n in found if n and n not in allowed)


def ask_directly(question):
    """The baseline: no tool, the model answers from memory."""
    client = _client()
    started = time.perf_counter()
    resp = _chat(client, [{"role": "user", "content": question}])
    return {"answer": (resp.choices[0].message.content or "").strip(),
            "tokens": resp.usage.total_tokens, "seconds": time.perf_counter() - started}


if __name__ == "__main__":
    questions = [
        "What do I dial for a fire in Japan?",
        "What is the police number in Australia?",
        "Which number do I call for an ambulance in Afghanistan?",
        "What is the poison control number in the United States?",
        "What is the emergency number in Atlantis?",
    ]
    totals = {"tool": [0, 0.0], "direct": [0, 0.0]}
    for q in questions:
        t, d = ask_with_tool(q), ask_directly(q)
        for k, r in (("tool", t), ("direct", d)):
            totals[k][0] += r["tokens"]
            totals[k][1] += r["seconds"]
        print(f"\nQ: {q}")
        print(f"  tool   {t['tokens']:>5} tokens {t['seconds']:.2f}s  calls={t['calls']}")
        print(f"         {t['answer']}")
        if t["ungrounded_numbers"]:
            print(f"         WARNING numbers the tool never returned: {t['ungrounded_numbers']}")
        print(f"  direct {d['tokens']:>5} tokens {d['seconds']:.2f}s")
        print(f"         {d['answer']}")
    n = len(questions)
    print(f"\nAverage per question: tool {totals['tool'][0] / n:.0f} tokens, "
          f"{totals['tool'][1] / n:.2f}s | direct {totals['direct'][0] / n:.0f} tokens, "
          f"{totals['direct'][1] / n:.2f}s")
