import re

from utils import token_usage
from utils.model_fallback import busy_error, describe_model_error
from utils.client import (
    GEMINI_MODEL,
    GROQ_MODEL,
    get_gemini_llm,
    get_groq_llm,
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


def _invoke_counted(llm, prompt, provider, model, accumulator, branch):
    """Invoke a LangChain model and record what the call cost.

    Returns the message content, or "" when the model returned nothing. The
    caller keeps its own try/except: a provider failure is a fallback signal,
    not this function's business.
    """
    message = llm.invoke(prompt)
    token_usage.record(
        accumulator, message, provider=provider, model=model, branch=branch
    )
    return getattr(message, "content", None) or ""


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

        # Try Groq (LangChain) first
        if (groq_llm := get_groq_llm()) is not None:
            try:
                content = _invoke_counted(
                    groq_llm, prompt, "groq", GROQ_MODEL, usage, "short"
                )
                generated_subject = _clean_subject(content)

                # Strictly enforce max_length - truncate if necessary
                if len(generated_subject) <= max_length:
                    return generated_subject
                return _truncate_with_word_boundary(generated_subject, max_length)
            except Exception as e:
                provider_errors.append(e)
                print(f"Error generating subject with Groq (LangChain), trying Gemini: {describe_model_error(e)}")

        # Fallback to Gemini (LangChain)
        if (gemini_llm := get_gemini_llm()) is not None:
            try:
                content = _invoke_counted(
                    gemini_llm, prompt, "gemini", GEMINI_MODEL, usage, "short"
                )
                generated_subject = _clean_subject(content)

                # Strictly enforce max_length - truncate if necessary
                if len(generated_subject) <= max_length:
                    return generated_subject
                return _truncate_with_word_boundary(generated_subject, max_length)
            except Exception as e:
                provider_errors.append(e)
                print(f"Error generating subject with Gemini (LangChain): {describe_model_error(e)}")

        _raise_if_busy(provider_errors)

        # Final fallback: return original description
        print("Error generating subject, using truncated description")
        return truncated

    # ---------- CASE 2: Long description ----------

    # Try Groq (LangChain) first
    if (groq_llm := get_groq_llm()) is not None:
        try:
            content = _invoke_counted(
                groq_llm, prompt, "groq", GROQ_MODEL, usage, "long"
            )
            generated_subject = str(content).strip().strip('"').strip("'") or "General Inquiry"

            # Strictly enforce max_length (70 characters)
            if len(generated_subject) <= max_length:
                return generated_subject
            return _truncate_with_word_boundary(generated_subject, max_length)
        except Exception as e:
            provider_errors.append(e)
            print(f"Error generating subject with Groq (LangChain), trying Gemini: {describe_model_error(e)}")

    # Fallback to Gemini (LangChain)
    if (gemini_llm := get_gemini_llm()) is not None:
        try:
            content = _invoke_counted(
                gemini_llm, prompt, "gemini", GEMINI_MODEL, usage, "long"
            )
            generated_subject = str(content).strip().strip('"').strip("'") or "General Inquiry"

            # Strictly enforce max_length
            if len(generated_subject) <= max_length:
                return generated_subject
            return _truncate_with_word_boundary(generated_subject, max_length)

        except Exception as e:
            provider_errors.append(e)
            print(f"Error generating subject with Gemini (LangChain): {describe_model_error(e)}")

    _raise_if_busy(provider_errors)

    # Final fallback: return truncated description (strictly enforce max_length)
    print("Error generating subject from description, using truncated description")
    return _truncate_with_word_boundary(description, max_length)