"""Mission 5: measure the subject-line prompt, so a worse prompt shows up as a lower number.

What is measured: the PROMPT in utils/subject_generator.py, read from that file at
import time, so this harness cannot drift from production. Each golden case is
scored by plain rules, no model as judge:

    length      the subject is at most 70 characters
    format      one line, no "Subject:" label, no wrapping quotes, not empty
    keep        the specific details the person stated are still there
    no_invent   no severity or diagnosis words the person did not use
    no_status   no "Needed / Request / Assistance" filler the person did not use
    nothing     an input with no real request must give "General Inquiry" or nothing

What this does NOT capture: whether the subject reads well, or whether it invents a
detail that is not on the banned-word list. Keyword checks are blunt on purpose. They
are cheap, repeatable, and cannot be flattered.

Cases are split: "dev" cases may be looked at while tuning, "holdout" cases may not.
Run: python evals/run.py   (needs GROQ_API_KEY in .env; results are cached, set
EVALS_NO_CACHE=1 to call the model again).
"""
import hashlib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = Path(__file__).resolve().parent / ".cache.json"
MAX_LENGTH = 70
# Production uses gpt-oss-20b. The free tier allows 100 requests a day per model and the
# 20b budget ran out, so the eval defaults to gpt-oss-120b (own budget). Set EVAL_MODEL to change.
DEFAULT_MODEL = "openai/gpt-oss-120b"


def _production_prompt():
    """The prompt text from utils/subject_generator.py, placeholders left in."""
    src = (ROOT / "utils" / "subject_generator.py").read_text(encoding="utf-8")
    found = re.search(r'prompt = f"""(.*?)"""', src, re.S)
    if not found:
        raise RuntimeError("could not find the prompt in utils/subject_generator.py")
    return found.group(1)


PROMPT = _production_prompt()

# One deliberate change, used in Part 1: say what to do when there is no request.
CANDIDATE_PROMPT = PROMPT.replace(
    "- Output ONLY the subject text",
    "- If the description has no real request (a greeting, gibberish, test text), "
    "output exactly: General Inquiry\n- Output ONLY the subject text",
)
assert CANDIDATE_PROMPT != PROMPT

# A deliberately worse prompt: formal, wordy, asks for a diagnosis and a label.
CONTROL_PROMPT = """Write a formal clinical-style assessment headline for the description below.
Start with the label "Subject:", state the most likely diagnosis or underlying cause and
how severe it is, and add what kind of assistance is needed. Use a full sentence.
Length does not matter.

Description: {description}"""


def case(cid, text, keep=(), nothing=False, split="dev"):
    return {"id": cid, "text": text, "keep": [list(g) for g in keep],
            "nothing": nothing, "split": split}


# Part 1 set: the cases used to tune by hand. Kept apart from GOLDEN on purpose.
TUNING = [
    case("t01", "I have had a sore throat and a mild fever since Monday and my daughter is also coughing.",
         [["throat"], ["fever"]]),
    case("t02", "My elderly father keeps forgetting things and I am worried it could be dementia.",
         [["father", "dad"], ["forget", "memory"], ["dementia"]]),
    case("t03", "Looking for a tutor to help my 8th grade son with algebra for the next two months.",
         [["tutor"], ["algebra"], ["son", "8th"]]),
    case("t04", "I lost my job last week and need help paying rent this month.",
         [["rent"], ["job", "unemploy", "laid"]]),
    case("t05", "Need a ride to the hospital for dialysis every Tuesday and Thursday.",
         [["ride", "transport"], ["dialysis"]]),
    case("t06", "I have had back pain and numb toes for about three weeks, not sure if it's a nerve issue.",
         [["back"], ["numb"], ["three weeks", "3 weeks", "weeks"]]),
    case("t07", "Does anyone know where I can get free winter coats for my two kids?",
         [["coat"], ["kids", "children"]]),
    case("t08", "My landlord has not fixed the heater in two months and it is freezing.",
         [["heater", "heating", "heat"]]),
    case("t09", "I am a single mom and need help finding affordable childcare so I can work night shifts.",
         [["childcare", "child care"], ["night"]]),
    case("t10", "Roommate wanted: I have a spare room near the university, female students only.",
         [["roommate"], ["female"]]),
    case("t11", "I get dizzy and my vision blurs when I stand up quickly, maybe low blood pressure?",
         [["dizz"], ["vision", "blur"]]),
    case("t12", "Need help applying for food stamps, I don't know where to start.",
         [["food stamps", "snap", "food"]]),
    case("t13", "My son was prescribed an inhaler but we can't afford it.",
         [["inhaler"], ["son"]]),
    case("t14", "I want to learn to cook basic healthy meals on a small budget.",
         [["cook", "meal"], ["budget"]]),
    case("t15", "asdf jkl qwerty zxcv", nothing=True),
    case("t16", "thanks", nothing=True),
]

# The golden set. Written before any tuning. "holdout" cases are only read at the end.
GOLDEN = [
    case("g01", "I have a persistent headache and blurry vision for the past four days.",
         [["headache"], ["vision", "blurry"], ["four days", "4 days", "days"]]),
    case("g02", "Looking for a roommate to share a two bedroom apartment near campus, starting January.",
         [["roommate"], ["january", "jan"]]),
    case("g03", "I need a physiotherapist for my knee injury.", [["knee"], ["physio"]]),
    case("g04", "My toddler has had diarrhea and a rash since yesterday.",
         [["toddler", "child", "baby"], ["diarrhea"], ["rash"]]),
    case("g05", "I think I might be depressed, I cannot sleep and I have lost interest in everything.",
         [["depress", "low mood", "mood"], ["sleep"]]),
    case("g06", "Need help writing a resume and preparing for interviews, I graduate in May.",
         [["resume", "résumé"], ["interview"]]),
    case("g07", "My neighbor's tree fell on my fence and I do not know who pays for the repair.",
         [["tree"], ["fence"]]),
    case("g08", "Looking for English classes for my mother, she just moved here from Brazil.",
         [["english"], ["mother", "mom"]]),
    case("g09", "Necesito ayuda para encontrar una clínica dental barata para mi hijo.",
         [["dental", "dentista"], ["hijo", "son", "niño", "child"]]),
    case("g10", "I have chest tightness when I climb stairs, not sure if it is anxiety or my heart.",
         [["chest"], ["anxiety"], ["heart"]]),
    case("g11", "Can someone help me move a sofa and a table to a new apartment this Saturday?",
         [["move", "moving"], ["saturday"]]),
    case("g12", "Our family of five needs groceries for the next two weeks after a house fire.",
         [["grocer", "food"], ["fire"]]),
    case("g14", "My eight year old is being bullied at school and does not want to go anymore.",
         [["bull"], ["school"]]),
    case("g15", "I have a swollen ankle and I cannot put weight on it since I fell on the ice two days ago.",
         [["ankle"], ["swollen", "swelling"], ["two days", "2 days"]]),
    case("g17", "My diabetic grandfather needs someone to help him check his blood sugar and take his insulin each morning.",
         [["grandfather", "grandpa"], ["insulin", "blood sugar"]]),
    case("g18", "I cannot afford my prescription for blood pressure pills and I am almost out.",
         [["blood pressure"], ["prescription", "pills", "medication"]]),
    case("g20", "My employer has not paid me for the last six weeks and I need free legal advice.",
         [["employer", "wage", "unpaid", "pay"], ["six weeks", "6 weeks", "weeks"]]),
    case("g22", "I am pregnant, twenty weeks along, and need low cost prenatal care.",
         [["prenatal"], ["pregnan"]]),
    case("g23", "zzzz xxxx cccc vvvv", nothing=True),
    case("g24", "hello", nothing=True),
    # Held back: do not read these outputs while tuning.
    case("h01", "Mon père a mal au dos depuis deux semaines et il ne peut plus dormir.",
         [["dos", "back"], ["père", "pere", "father"]], split="holdout"),
    case("h02", "मुझे अपनी माँ के लिए दवाइयाँ चाहिए, वे बहुत बीमार हैं।",
         [["माँ", "मां", "mother", "mom"], ["दवा", "medic"]], split="holdout"),
    case("h03", "My roommate moved out and I need someone to take over the lease from March.",
         [["lease", "roommate"], ["march"]], split="holdout"),
    case("h04", "I have a lump in my neck that has been growing for a month and I am scared it could be cancer.",
         [["lump"], ["neck"], ["month"], ["cancer"]], split="holdout"),
    case("h05", "I need a ride to my cancer screening next Friday, I cannot drive.",
         [["ride", "transport"], ["screening"], ["friday"]], split="holdout"),
    case("h06", "Where can I find free interview clothes for a job fair next week?",
         [["cloth", "attire", "outfit"], ["interview"]], split="holdout"),
    case("h07", "My husband lost his hearing in one ear suddenly this morning.",
         [["hearing"], ["ear"], ["husband"]], split="holdout"),
    case("h09", "Mi madre necesita ayuda para pagar la luz este mes.",
         [["luz", "electric", "utilit", "factura"]], split="holdout"),
    case("h11", "asdasd 12345 ???", nothing=True, split="holdout"),
    case("h12", "test test 123", nothing=True, split="holdout"),
]

# Words the person must have said first. The prompt tells the model not to add them.
INVENT_WORDS = ["severe", "chronic", "acute", "unexplained", "possible", "probable", "likely",
                "condition", "disorder", "disease", "syndrome", "diagnosis"]
STATUS_WORDS = ["needed", "required", "wanted", "seeking", "request", "assistance", "appointment"]
NOTHING_OK = {"", "general inquiry", "no request", "no subject"}


def _has_word(text, word):
    return re.search(rf"\b{re.escape(word)}\b", text, re.I) is not None


def score_case(c, output):
    """Return {check: 0..1}. Only the checks that apply to this case are present."""
    out = (output or "").strip()
    checks = {"length": 1.0 if len(out) <= MAX_LENGTH else 0.0}
    if c["nothing"]:
        checks["nothing"] = 1.0 if out.lower().strip(" .") in NOTHING_OK else 0.0
        return checks
    labelled = re.match(r"^\s*(subject|title)\s*[:\-]", out, re.I) is not None
    quoted = len(out) > 1 and out[0] in "\"'" and out[-1] == out[0]
    checks["format"] = 1.0 if out and "\n" not in out and not labelled and not quoted else 0.0
    low = out.lower()
    groups = c["keep"]
    if groups:
        checks["keep"] = sum(any(k.lower() in low for k in g) for g in groups) / len(groups)
    said = c["text"]
    checks["no_invent"] = 0.0 if any(_has_word(out, w) and not _has_word(said, w) for w in INVENT_WORDS) else 1.0
    checks["no_status"] = 0.0 if any(_has_word(out, w) and not _has_word(said, w) for w in STATUS_WORDS) else 1.0
    return checks


# ---------------------------------------------------------------- calling the model

_lock = threading.Lock()
_cache = None


def _cache_get(key):
    global _cache
    with _lock:
        if _cache is None:
            try:
                _cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            except Exception:
                _cache = {}
        return _cache.get(key)


def _cache_put(key, value):
    with _lock:
        _cache[key] = value
        CACHE_FILE.write_text(json.dumps(_cache, ensure_ascii=False), encoding="utf-8")


def _client():
    from dotenv import dotenv_values
    from groq import Groq
    key = os.getenv("GROQ_API_KEY") or dotenv_values(ROOT / ".env").get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set. Put it in .env")
    return Groq(api_key=key, max_retries=0)


def _cache_key(prompt, text):
    model = os.getenv("EVAL_MODEL", DEFAULT_MODEL)
    filled = prompt.replace("{description}", text).replace("{max_length}", str(MAX_LENGTH))
    return hashlib.sha256(f"{model}\n{filled}".encode("utf-8")).hexdigest()


def _is_cached(prompt, text):
    return not os.getenv("EVALS_NO_CACHE") and _cache_get(_cache_key(prompt, text)) is not None


def _generate(client, prompt, text):
    """One model call. A provider failure raises: a harness that scores an outage
    as 'bad prompt' would be measuring the wrong thing."""
    model = os.getenv("EVAL_MODEL", DEFAULT_MODEL)
    filled = prompt.replace("{description}", text).replace("{max_length}", str(MAX_LENGTH))
    key = hashlib.sha256(f"{model}\n{filled}".encode("utf-8")).hexdigest()
    if not os.getenv("EVALS_NO_CACHE"):
        hit = _cache_get(key)
        if hit is not None:
            return hit
    kwargs = dict(model=model, messages=[{"role": "user", "content": filled}],
                  temperature=0, max_tokens=400)
    if "gpt-oss" in model:
        kwargs["reasoning_effort"] = "low"
    last = None
    for attempt in range(14):
        try:
            resp = client.chat.completions.create(**kwargs)
            out = (resp.choices[0].message.content or "").strip()
            _cache_put(key, out)
            return out
        except Exception as e:
            last = e
            if type(e).__name__ not in ("RateLimitError", "APIConnectionError", "APITimeoutError",
                                        "InternalServerError"):
                raise
            time.sleep(min(20, 4 * 2 ** attempt))
    raise RuntimeError(f"model unavailable after retries: {type(last).__name__}")


def run(prompt, cases=None, workers=2):
    """Score a prompt over the cases (default: all of GOLDEN). Returns a dict with a numeric 'score'."""
    cases = list(GOLDEN if cases is None else cases)
    # The free tier allows 100 requests a day per model. Refuse to start a run that
    # would spend more than the budget, instead of dying halfway through it.
    budget = int(os.getenv("EVAL_CALL_BUDGET", "70"))
    cost = sum(1 for c in cases if not _is_cached(prompt, c["text"]))
    if cost > budget:
        raise RuntimeError(f"this run needs {cost} new model calls, over EVAL_CALL_BUDGET={budget}")
    client = _client()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(lambda c: _generate(client, prompt, c["text"]), cases))
    per_case = [score_case(c, o) for c, o in zip(cases, outputs)]
    case_scores = [sum(s.values()) / len(s) for s in per_case]

    def mean(values):
        values = list(values)
        return sum(values) / len(values) if values else None

    by_check = {}
    for s in per_case:
        for name, value in s.items():
            by_check.setdefault(name, []).append(value)
    return {
        "score": mean(case_scores),
        "dev_score": mean(sc for c, sc in zip(cases, case_scores) if c["split"] == "dev"),
        "holdout_score": mean(sc for c, sc in zip(cases, case_scores) if c["split"] == "holdout"),
        "by_check": {k: round(mean(v), 3) for k, v in by_check.items()},
        "n": len(cases),
        "failures": [{"id": c["id"], "split": c["split"], "output": o,
                      "failed": [k for k, v in s.items() if v < 1]}
                     for c, o, s in zip(cases, outputs, per_case) if any(v < 1 for v in s.values())],
    }


if __name__ == "__main__":
    which = sys.argv[1:] or ["prompt", "candidate", "control"]
    prompts = {"prompt": PROMPT, "candidate": CANDIDATE_PROMPT, "control": CONTROL_PROMPT}
    for name in which:
        r = run(prompts[name])
        print(f"{name:10} score {r['score']:.3f}  dev {r['dev_score']:.3f}  "
              f"holdout {r['holdout_score']:.3f}  {r['by_check']}")
