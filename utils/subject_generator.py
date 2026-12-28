import json
import re
import time

from utils import token_usage
from utils.model_fallback import (
    ModelChainBusy,
    ModelChainExhausted,
    ModelNotConfiguredError,
    ModelResponseError,
    run_model_chain,
)

# Raw SDK clients, not LangChain: importing LangChain cost most of the 13.6 s
# cold start (#322).
from utils.client import (
    GROQ_TEMPERATURE,
    get_gemini_client,
    get_groq_client,
    get_nvidia_client,
    has_groq,
)

# Strips a leading "Subject:" / "Title:" label that some models prepend despite
# being told not to.
_LABEL_RE = re.compile(r"^\s*(subject|title)\s*[:\-]\s*", re.IGNORECASE)


def _clean_subject(text) -> str:
    """Normalize a raw LLM subject: drop a leading label and surrounding quotes."""
    s = str(text).strip()
    s = _LABEL_RE.sub("", s)
    s = s.strip().strip('"').strip("'").strip()
    return s or "General Inquiry"


def _truncate_with_word_boundary(text: str, max_length: int) -> str:
    """
    Truncate text to max_length.
    Try to cut at the last space if it keeps at least 70% of max_length.
    Otherwise, hard truncate.
    """
    truncated = text[:max_length]
    # find last space index
    last_space = truncated.rfind(" ")

    # only cut at the word boundary if that boundary is close to max limit
    if last_space > max_length * 0.7:
        return truncated[:last_space].strip()

    return truncated.strip()

def _ms(start: float, end: float) -> int:
    return round((end - start) * 1000)


def _timed_client(get_client, timing: dict):
    """Return a provider client, recording how long keys and the client took (#322).

    has_groq() reads both keys from SSM and caches them, so the second call,
    get_client(), measures only the SDK import and client build. It is always
    called: has_groq() is a timer here, not a gate. Only the first attempt of a
    request is recorded; that is the one a cold start pays for.
    """
    t0 = time.perf_counter()
    has_groq()
    t1 = time.perf_counter()
    client = get_client()
    t2 = time.perf_counter()
    if timing["key_load_ms"] is None:
        timing["key_load_ms"] = _ms(t0, t1)
        timing["client_build_ms"] = _ms(t1, t2)
    return client


def _call_model(target, client, prompt):
    """Make one raw SDK call. Returns (response, content reader)."""
    if target.provider in ("groq", "nvidia"):
        kwargs = {}
        if target.provider == "groq" and target.reasoning_effort:
            kwargs["reasoning_effort"] = target.reasoning_effort
        response = client.chat.completions.create(
            model=target.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=GROQ_TEMPERATURE,
            **kwargs,
        )
        return response, lambda: response.choices[0].message.content

    if target.provider == "gemini":
        response = client.models.generate_content(
            model=target.model,
            contents=prompt,
            config={"temperature": GROQ_TEMPERATURE},
        )
        return response, lambda: response.text

    raise ModelResponseError(f"Unsupported model provider: {target.provider}")


def _invoke_counted(target, prompt, accumulator, branch, timing):
    """Call one model through its raw SDK and record what the call cost.

    Returns the message content, or "" when the model returned nothing. Usage
    is recorded before the content is read, so a call that answered and then
    failed to parse is still billed. The caller keeps its own try/except: a
    provider failure is a fallback signal, not this function's business.

    Every attempt's duration goes into `timing` even when it fails;
    `answered_by` is set only once a provider has returned a response.
    """
    if target.provider == "groq":
        client = _timed_client(get_groq_client, timing)
    elif target.provider == "nvidia":
        client = _timed_client(get_nvidia_client, timing)
    elif target.provider == "gemini":
        client = _timed_client(get_gemini_client, timing)
    else:
        raise ModelResponseError(f"Unsupported model provider: {target.provider}")
    if client is None:
        raise ModelNotConfiguredError(f"{target.provider} client not initialized")

    timing["model"] = target.model
    timing["answered_by"] = None
    timing["attempts"] += 1
    started = time.perf_counter()
    try:
        response, read_content = _call_model(target, client, prompt)
    finally:
        elapsed = _ms(started, time.perf_counter())
        timing["model_call_ms"] = (timing["model_call_ms"] or 0) + elapsed
    timing["answered_by"] = target.provider
    token_usage.record(
        accumulator, response, provider=target.provider, model=target.model,
        branch=branch,
    )
    return read_content() or ""


def generate_subject_from_description(description: str, max_length: int = 70) -> str:
    """Generate a subject line, reporting what the call cost.

    The accumulator lives here rather than inside the branching body below,
    which has eight exit points; a finally is the only way to log a total
    that is right on every one of them.
    """
    usage = token_usage.new_accumulator()
    # Where the time went, never what was said: no description or subject (#322).
    # With the model chain a request can try more than one model: `model` and
    # `answered_by` describe the last attempt, `model_call_ms` adds them all up.
    timing = {
        "answered_by": None,
        "model": None,
        "attempts": 0,
        "key_load_ms": None,
        "client_build_ms": None,
        "model_call_ms": None,
    }
    started = time.perf_counter()
    try:
        return _generate_subject(description, max_length, usage, timing)
    finally:
        token_usage.log_usage(
            "generate_subject", usage, description_chars=len(description or "")
        )
        timing["total_ms"] = _ms(started, time.perf_counter())
        print("SUBJECT_TIMING " + json.dumps(timing))


def _generate_subject(description: str, max_length: int, usage: dict, timing: dict) -> str:
    """
    Generate a concise subject summary from a description using LLM.
    Automatically generates a subject without asking the user for input.
    
    Args:
        description: The user's description/question
        max_length: Maximum character length for the generated subject (default: 70)
        
    Returns:
        str: A concise subject summary (max max_length characters, strictly enforced)
    """
    if not description or not description.strip():
        return "General Inquiry"[:max_length]
    
    description = description.strip()

    prompt = f"""You are writing the subject line for a help request. Produce ONE concise, specific subject (max {max_length} characters) for the description below. Write it as the person's own request or concern, never as a diagnosis or clinical assessment.

Rules:
- Write a concise noun phrase, like a news headline.
- Include the specific details actually stated (symptoms, who it's for, type, timeframe), and keep meaning-critical words exactly (e.g. "roommate" is not "room").
- If the person raises a possible cause, body part, or specialty they are worried about (e.g. "not sure if it's my heart"), keep that cue but frame it as THEIR concern (e.g. "Heart Concern"), NOT as a diagnosis. Do not add words like "Possible", "Issue", "Condition", or "Disorder" that they did not say.
- Do not introduce assessment, severity, or certainty words the person did not use (e.g. "severe", "chronic", "acute", "unexplained").
- Do NOT over-generalize away specifics: keep "ringing / congestion" (not "ear problem"); keep BOTH symptoms if two are stated; keep a stated timeframe like "short/mid term".
- Name the thing itself; do NOT append status words like "Needed", "Required", "Wanted", "Seeking", "Request", "Assistance", or "Appointment". E.g. "Knee Injury Physiotherapy Needed" -> "Knee Injury Physiotherapy".
- Do not invent details.
- Output ONLY the subject text: no quotes, no "Subject:"/"Title:" label, no explanation.

Examples (description -> subject):
"My ears feel clogged and are ringing lately." -> Ear Congestion and Ringing
"I feel tired and short of breath on stairs, not sure if it's my heart." -> Fatigue and Breathlessness, Heart Concern
"Single male looking for a roommate to share a room for rent, short/mid term." -> Single Male Roommate for Rent (Short/Mid Term)

Description: {description}"""

    branch = "short" if len(description) <= max_length else "long"

    def invoke(target):
        return _invoke_counted(target, prompt, usage, branch, timing)

    try:
        content = run_model_chain(
            invoke=invoke,
            is_valid=lambda result: isinstance(result, str) and bool(result.strip()),
            operation="generate_subject",
        )
    except ModelChainBusy:
        raise
    except ModelChainExhausted:
        # Preserve the non-busy fallback without logging user text.
        print("Error generating subject, using truncated description")
        if branch == "short":
            return description[:max_length]
        return _truncate_with_word_boundary(description, max_length)

    if branch == "short":
        generated_subject = _clean_subject(content)
    else:
        generated_subject = (
            str(content).strip().strip('"').strip("'") or "General Inquiry"
        )

    if len(generated_subject) <= max_length:
        return generated_subject
    return _truncate_with_word_boundary(generated_subject, max_length)
