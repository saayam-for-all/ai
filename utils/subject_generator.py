import re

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
from utils.client import GROQ_TEMPERATURE, get_gemini_client, get_groq_client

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

def _invoke_counted(target, prompt, accumulator, branch):
    """Call one model through its raw SDK and record what the call cost.

    Returns the message content, or "" when the model returned nothing. Usage
    is recorded before the content is read, so a call that answered and then
    failed to parse is still billed. The caller keeps its own try/except: a
    provider failure is a fallback signal, not this function's business.
    """
    if target.provider == "groq":
        client = get_groq_client()
        if client is None:
            raise ModelNotConfiguredError("Groq client not initialized")
        kwargs = {}
        if target.reasoning_effort:
            kwargs["reasoning_effort"] = target.reasoning_effort
        response = client.chat.completions.create(
            model=target.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=GROQ_TEMPERATURE,
            **kwargs,
        )
        token_usage.record(
            accumulator, response, provider=target.provider, model=target.model,
            branch=branch,
        )
        return response.choices[0].message.content or ""

    if target.provider == "gemini":
        client = get_gemini_client()
        if client is None:
            raise ModelNotConfiguredError("Gemini client not initialized")
        response = client.models.generate_content(
            model=target.model,
            contents=prompt,
            config={"temperature": GROQ_TEMPERATURE},
        )
        token_usage.record(
            accumulator, response, provider=target.provider, model=target.model,
            branch=branch,
        )
        return response.text or ""

    raise ModelResponseError(f"Unsupported model provider: {target.provider}")


def generate_subject_from_description(description: str, max_length: int = 70) -> str:
    """Generate a subject line, reporting what the call cost.

    The accumulator lives here rather than inside the branching body below,
    which has eight exit points; a finally is the only way to log a total
    that is right on every one of them.
    """
    usage = token_usage.new_accumulator()
    try:
        return _generate_subject(description, max_length, usage)
    finally:
        token_usage.log_usage(
            "generate_subject", usage, description_chars=len(description or "")
        )


def _generate_subject(description: str, max_length: int, usage: dict) -> str:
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
        return _invoke_counted(target, prompt, usage, branch)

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
