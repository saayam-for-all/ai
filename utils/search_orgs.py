"""More Organizations: the AI half of the Request Details Organizations tab.

This module is called two ways, and both matter:

  * through API Gateway as the "More Organizations" endpoint, and
  * synchronously by the data team's `saayam-org-aggregator` behind
    `v1/ml/orgAggregatorList`, which does `lambda.invoke(...)` and then reads
    `payload["body"]["organizations"]`.

That second caller is the reason `lambda_function._response` must keep `body`
as an object rather than a JSON string, and the reason the field names below
are a contract rather than an implementation detail. See issue #170.
"""

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from utils import token_usage
from utils.model_fallback import busy_error


# -----------------------------
# 1. JSON Schema Definition
# -----------------------------
class Organization(BaseModel):
    organization_name: str = Field(description="Name of the organization")
    org_type: str = Field(description="Type of organization: 'nonprofit' or 'for-profit'")
    size: str = Field(description="Size of the organization: 'small', 'medium', or 'large'")
    rating: float = Field(description="Rating normalized to a 0.0-5.0 scale with one decimal place (e.g., Charity Navigator 95/100 becomes 4.8). Use 0.0 if not available.")
    location: str = Field(description="Address of the organization")
    contact: str = Field(description="Phone number of the organization")
    email: str = Field(description="Email address of the organization")
    source: str = Field(description="URL of a reputable source verifying the organization's legitimacy")
    web_url: str = Field(description="URL of the organization's website")
    mission: str = Field(description="A 3-line summary of the organization's mission")
    description: str = Field(description="A 3-line summary of what the organization does")
    relevance: str = Field(description="A 3-line summary of why the organization is relevant to the request")
    causes: str = Field(
        default="",
        description="Comma separated cause areas this organization works in, for example 'Housing, Food Security'",
    )


class OrganizationList(BaseModel):
    organizations: list[Organization] = Field(
        description="List of 6 reputable organizations: 3 nonprofit and 3 for-profit"
    )


parser = JsonOutputParser(pydantic_object=OrganizationList)

# The Organizations tab renders these columns, and the ml-api aggregator
# selects a subset of these names out of our rows. Nothing here may be
# dropped or renamed without telling both teams first.
ORGANIZATION_FIELDS = (
    "organization_name",
    "org_type",
    "size",
    "rating",
    "location",
    "contact",
    "email",
    "source",
    "web_url",
    "mission",
    "description",
    "relevance",
    "causes",
)

_SIZES = ("small", "medium", "large")


class OrganizationSearchError(RuntimeError):
    """Every configured provider failed to produce organizations."""


class OrganizationSearchBusy(OrganizationSearchError):
    """Every provider was rate limited or timed out (#277).

    A subclass, so anything that catches OrganizationSearchError still does.
    The handler catches this first and answers with AI_BUSY.
    """

    def __init__(self, message, retry_after_seconds):
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


# -----------------------------
# 2. Model Loaders
# -----------------------------
def load_llm():
    """Groq chat model, or None when no Groq key is configured."""
    from utils.client import GROQ_MODEL, create_chat_model, has_groq
    from utils.model_fallback import ModelTarget

    if not has_groq():
        return None
    # gpt-oss reasoning models: keep effort low so the JSON output is fast and reliable.
    reasoning_effort = "low" if "gpt-oss" in GROQ_MODEL else None
    return create_chat_model(
        ModelTarget(provider="groq", model=GROQ_MODEL, reasoning_effort=reasoning_effort),
        temperature=0.1,
    )


def load_fallback_llm():
    """Gemini chat model, or None when no Gemini key is configured.

    Answer generation has had a Gemini fallback since the Groq model migration
    in PR #150; organization search did not, so a Groq outage or another
    retired model id took the whole Organizations tab down. It has one now.
    """
    from utils.client import get_gemini_llm

    return get_gemini_llm()


def _providers():
    """(name, model) pairs to try in order. Groq first, Gemini as fallback."""
    return [
        ("groq", load_llm),
        ("gemini", load_fallback_llm),
    ]


# -----------------------------
# 3. Prompt Builder Function
# -----------------------------
def build_prompt(subject: str, description: str, location: str):
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You are a safety-focused assistant that helps people find reputable organizations. "
            "Provide only verified, trustworthy organizations at or near the location given in the request. "
            "Exclude unverified forums, low-trust sites, or questionable sources. "
            "You must return exactly 3 nonprofit organizations and 3 for-profit organizations (6 total). "
            "For each organization, include its type (nonprofit or for-profit), size (small, medium, or large), "
            "and a rating normalized to a 0.0-5.0 scale with one decimal place (e.g., a Charity Navigator score of 95/100 becomes 4.8; Google/BBB ratings are already on a 5-point scale). Use 0.0 if unavailable."
        ),
        (
            "human",
            (
                "Return a JSON object following this schema:\n"
                "{format_instructions}\n\n"
                "List exactly 6 reputable organizations related to the subject and description below:\n"
                "- 3 nonprofit organizations\n"
                "- 3 for-profit organizations\n\n"
                "Prioritize organizations closest to the provided location.\n"
                "For each organization include: name, org_type (nonprofit or for-profit), "
                "size (small/medium/large based on employee count or operational scale), "
                "rating (normalized to 0.0-5.0 scale, one decimal place; convert Charity Navigator by dividing by 20; use 0.0 if unavailable), "
                "address, phone number, email, source URL, web URL, mission statement, "
                "description of services, a 3-line summary of relevance to this request, "
                "and causes (comma separated cause areas the organization works in).\n\n"
                # The request goes last. Groq caches the matching start of a
                # prompt, so the fixed text above is reused across requests
                # and only these three lines change (#277).
                "Subject: {subject}\n"
                "Description: {description}\n"
                "Location: {location}"
            ),
        ),
    ])
    return prompt


# -----------------------------
# 4. Normalisation
# -----------------------------
def _normalize_rating(value):
    """Coerce a rating onto the 0.0-5.0 scale the Organizations tab renders.

    The model is asked for a 5-point scale but sometimes returns the source
    scale it read - a Charity Navigator 95, a percentage - and sometimes a
    string. An out-of-range number in a sortable column is worse than a 0.0,
    because the tab sorts by rating by default.
    """
    try:
        rating = float(value)
    except (TypeError, ValueError):
        return 0.0
    if rating < 0:
        return 0.0
    if rating > 5:
        # 0-100 scales (Charity Navigator, percentages) divide by 20.
        rating = rating / 20 if rating <= 100 else 5.0
    return round(min(rating, 5.0), 1)


def _normalize_size(value):
    text = str(value or "").strip().lower()
    for size in _SIZES:
        if size in text:
            return size
    return ""


def _normalize_org_type(value):
    text = str(value or "").strip().lower().replace("_", "-").replace(" ", "-")
    if "non" in text and "profit" in text:
        return "nonprofit"
    if "profit" in text:
        return "for-profit"
    return ""


def normalize_organization(org, location=None, category=None):
    """Return one organization with every contract field present and sane.

    The aggregator builds a DataFrame from these rows and then selects columns
    by name. A row missing a key becomes a NaN column, or a KeyError in the
    merge, in a different repository. Every field in ORGANIZATION_FIELDS is
    always present.
    """
    org = dict(org or {})
    normalized = {field: org.get(field, "") for field in ORGANIZATION_FIELDS}

    normalized["rating"] = _normalize_rating(org.get("rating"))
    normalized["size"] = _normalize_size(org.get("size"))
    normalized["org_type"] = _normalize_org_type(org.get("org_type"))

    for field in ORGANIZATION_FIELDS:
        if field not in ("rating",) and normalized[field] is None:
            normalized[field] = ""

    if not str(normalized["location"]).strip() and location:
        normalized["location"] = location
    if not str(normalized["causes"]).strip() and category:
        normalized["causes"] = category

    return normalized


def normalize_result(result, location=None, category=None):
    """Coerce a model result into {"organizations": [...]}"""
    if isinstance(result, list):
        organizations = result
    elif isinstance(result, dict):
        organizations = result.get("organizations") or []
    else:
        organizations = []

    return {
        "organizations": [
            normalize_organization(org, location=location, category=category)
            for org in organizations
            if isinstance(org, dict)
        ]
    }


# -----------------------------
# 5. Main Function
# -----------------------------
def _invoke_provider(llm, prompt, subject, description, location, usage=None, name=""):
    """Run one provider's chain. Split out so the fallback loop is testable.

    The chain is deliberately not `prompt | llm | parser` any more. That form
    hands the parser's output straight back, and the AIMessage - the only thing
    carrying the token counts - is discarded in between, which is why
    organization search was the one service that could not report its usage
    (issue #159). Invoking the model and the parser as two steps costs nothing
    and keeps the message in reach.
    """
    message = (prompt | llm).invoke({
        "subject": subject,
        "description": description,
        "location": location,
        "format_instructions": parser.get_format_instructions(),
    })
    token_usage.record(
        usage, message, provider=name or "unknown", model=_model_name(llm)
    )
    return parser.invoke(message)


def _model_name(llm) -> str:
    """Best-effort model id off a LangChain chat model, for the usage record."""
    for attribute in ("model_name", "model"):
        value = getattr(llm, attribute, None)
        if isinstance(value, str) and value:
            return value
    return type(llm).__name__



def find_organizations(subject: str, description: str, location: str, category: str | None = None):
    """Return {"organizations": [...]} for the request, trying each provider.

    Raises OrganizationSearchError when every provider fails, so the handler
    can report a real failure instead of an empty success.
    """
    prompt = build_prompt(subject, description, location)
    failures = []
    # The exceptions themselves, for the busy check. A provider that isn't
    # configured is skipped and stays out of this list.
    provider_errors = []
    answered = False
    usage = token_usage.new_accumulator()

    for name, loader in _providers():
        try:
            llm = loader()
        except Exception as e:
            provider_errors.append(e)
            failures.append(f"{name}: loader failed: {type(e).__name__}: {e}")
            continue

        if llm is None:
            failures.append(f"{name}: not configured")
            continue

        try:
            raw = _invoke_provider(
                llm, prompt, subject, description, location, usage, name
            )
        except Exception as e:
            print(f"WARN: organization search via {name} failed: {type(e).__name__}: {e}")
            provider_errors.append(e)
            failures.append(f"{name}: {type(e).__name__}: {e}")
            continue

        answered = True

        result = normalize_result(raw, location=location, category=category)
        if result["organizations"]:
            print(f"LOG: organization search served by {name}, "
                  f"{len(result['organizations'])} organizations")
            token_usage.log_usage(
                "search_orgs", usage, served_by=name,
                organizations=len(result["organizations"]),
            )
            return result

        failures.append(f"{name}: returned no organizations")

    # Every provider failed, and the ones that failed after answering still
    # cost tokens. Report before raising or that spend goes unrecorded.
    token_usage.log_usage("search_orgs", usage, served_by=None, failures=len(failures))
    # A provider that answered (even with nothing) means the models aren't
    # busy, so only check when none did.
    busy = None if answered else busy_error(provider_errors, "search_orgs")
    if busy is not None:
        raise OrganizationSearchBusy(str(busy), busy.retry_after_seconds)
    raise OrganizationSearchError("; ".join(failures) or "no provider configured")
