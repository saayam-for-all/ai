import json
import re
import time

from utils import token_usage
from utils.model_fallback import busy_error, describe_model_error
# Groq only until this moves onto the shared model chain (#277).
from utils.client import (
    GROQ_MODEL,
    GROQ_REASONING_EFFORT,
    GROQ_TEMPERATURE,
    get_groq_client,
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

def _raise_if_busy(provider_errors):
    """Every provider was rate limited or timed out: say so (#277).

    Without this the description's first 70 characters came back as if a model
    had written them. The handler turns this into the AI_BUSY response, and the
    web client falls back to its own subject.
    """
    busy = busy_error(provider_errors, "generate_subject")
    if busy is not None:
        raise busy


def _ms(start: float, end: float) -> int:
    return round((end - start) * 1000)


def _timed_groq_client(timing: dict):
    """Return the Groq client, recording how long keys and the client took (#322).

    has_groq() reads the keys from SSM and caches them, so the second call,
    get_groq_client(), measures only the SDK import and client build. It is
    always called: has_groq() is a timer here, not a gate.
    """
    t0 = time.perf_counter()
    has_groq()
    t1 = time.perf_counter()
    client = get_groq_client()
    t2 = time.perf_counter()
    timing["key_load_ms"] = _ms(t0, t1)
    timing["client_build_ms"] = _ms(t1, t2)
    return client


def _invoke_counted(client, prompt, provider, model, accumulator, branch, timing):
    """Call Groq through the raw SDK and record what the call cost.

    Returns the message content, or "" when the model returned nothing. Usage
    is recorded before the content is read, so a call that answered and then
    failed to parse is still billed. The caller keeps its own try/except: a
    provider failure is a fallback signal, not this function's business.

    The call's duration goes into `timing` even when it fails; `answered_by`
    is set only once the provider has returned a response.
    """
    timing["model"] = model
    started = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=GROQ_TEMPERATURE,
            reasoning_effort=GROQ_REASONING_EFFORT,
        )
    finally:
        timing["model_call_ms"] = _ms(started, time.perf_counter())
    timing["answered_by"] = provider
    token_usage.record(
        accumulator, response, provider=provider, model=model, branch=branch
    )
    return response.choices[0].message.content or ""


def generate_subject_from_description(description: str, max_length: int = 70) -> str:
    """Generate a subject line, reporting what the call cost.

    The accumulator lives here rather than inside the branching body below,
    which has eight exit points; a finally is the only way to log a total
    that is right on every one of them.
    """
    usage = token_usage.new_accumulator()
    # Where the time went, never what was said: no description or subject (#322).
    timing = {
        "answered_by": None,
        "model": None,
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

    # declaring prompt
    # Every provider failure, so the end of each branch can tell "all busy"
    # apart from "something else went wrong".
    provider_errors = []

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

    # ---------- CASE 1: Short description ----------

    # If description is already short enough, use it directly (with some processing)
    if len(description) <= max_length:
        # generate a better summary if possible, but fallback to truncated description
        truncated = description[:max_length]

        # Try Groq first
        if (groq_client := _timed_groq_client(timing)) is not None:
            try:
                content = _invoke_counted(
                    groq_client, prompt, "groq", GROQ_MODEL, usage, "short", timing
                )
                generated_subject = _clean_subject(content)

                # Strictly enforce max_length - truncate if necessary
                if len(generated_subject) <= max_length:
                    return generated_subject
                return _truncate_with_word_boundary(generated_subject, max_length)
            except Exception as e:
                provider_errors.append(e)
                print(f"Error generating subject with Groq: {describe_model_error(e)}")

        _raise_if_busy(provider_errors)

        # Final fallback: return original description
        print("Error generating subject, using truncated description")
        return truncated

    # ---------- CASE 2: Long description ----------

    # Try Groq first
    if (groq_client := _timed_groq_client(timing)) is not None:
        try:
            content = _invoke_counted(
                groq_client, prompt, "groq", GROQ_MODEL, usage, "long", timing
            )
            generated_subject = str(content).strip().strip('"').strip("'") or "General Inquiry"

            # Strictly enforce max_length (70 characters)
            if len(generated_subject) <= max_length:
                return generated_subject
            return _truncate_with_word_boundary(generated_subject, max_length)
        except Exception as e:
            provider_errors.append(e)
            print(f"Error generating subject with Groq: {describe_model_error(e)}")

    _raise_if_busy(provider_errors)

    # Final fallback: return truncated description (strictly enforce max_length)
    print("Error generating subject from description, using truncated description")
    return _truncate_with_word_boundary(description, max_length)