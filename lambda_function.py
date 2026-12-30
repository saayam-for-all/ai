import functools
import os
import re
from pathlib import Path
import json
import logging
import time
from utils.answer_cache import AnswerCache, build_answer_cache_key
from utils.org_search_cache import (
    OrganizationSearchCache,
    build_org_search_cache_key,
)
from utils.model_fallback import (
    DEFAULT_RETRY_AFTER_SECONDS,
    ModelChainBusy,
    ModelChainExhausted,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Leave a small cushion so we return before Lambda's hard kill (#283).
_REQUEST_DEADLINE_CUSHION_SECONDS = 0.25

# -------------------------------------------------------------
# Common Utility Helpers
# -------------------------------------------------------------


def _request_deadline(context) -> float | None:
    """Absolute ``time.monotonic()`` cutoff from Lambda remaining time, if any."""
    if context is None:
        return None
    getter = getattr(context, "get_remaining_time_in_millis", None)
    if not callable(getter):
        return None
    remaining_s = getter() / 1000.0
    return time.monotonic() + max(0.0, remaining_s - _REQUEST_DEADLINE_CUSHION_SECONDS)


def _parse_event_body(event: dict) -> dict:
    """Parse event body from different input formats"""
    raw_body = event.get("body")
    if isinstance(raw_body, str):
        return json.loads(raw_body)
    if isinstance(raw_body, dict):
        return raw_body
    return event


def get_client_ip(event):
    """Extract client IP from request event headers/context"""
    try:
        return event["requestContext"]["http"]["sourceIp"]
    except (KeyError, TypeError):
        pass
    try:
        return event["requestContext"]["identity"]["sourceIp"]
    except (KeyError, TypeError):
        pass
    headers = event.get("headers") or {}
    xff = headers.get("X-Forwarded-For") or headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return None


def _lookup_request(user_id, req_id, any_owner=False):
    """Read a request row from Postgres, importing the driver lazily.

    The row has to belong to `user_id`. `any_owner` drops that, and is only for
    a role `_verified_staff_role` returned.

    utils.request_db imports psycopg2, a compiled C extension. Importing it at
    module scope meant that any psycopg2 problem - most obviously a wheel built
    for a different Python minor version than the function's configured runtime
    - failed the whole module and took predict_category, generate_subject,
    emergency_contacts and search_orgs down with it, before a single line of
    handler code ran. generate_answer is the only service that needs the
    database, so it is the only one that should pay for it.
    """
    from utils.request_db import get_request_full_details

    return get_request_full_details(user_id, req_id, any_owner=any_owner)


_SIGN_IN_VERIFIER = None


def _sign_in_verifier():
    """The sign-in check, built on first use from the function's settings,
    or None until they are set (services/cognito_token.py)."""
    global _SIGN_IN_VERIFIER
    if _SIGN_IN_VERIFIER is None:
        from services.cognito_token import verifier_from_env

        _SIGN_IN_VERIFIER = verifier_from_env()
    return _SIGN_IN_VERIFIER


def _verified_staff_role(event):
    """"Steward", "Admin" or "Super Admin" if the caller's login is real and says
    so, otherwise None.

    Only the ID token in the Authorization header counts, once it passes the
    check. A role written anywhere else in the event is ignored. This can only
    ever add access, so any problem with it means None, and the caller gets the
    answer they would have had anyway.
    """
    try:
        from services.caller import caller_from_claims
        from services.cognito_token import KeysUnavailable, TokenError, bearer_token
        from services.id_handling import STEWARD_AND_ABOVE

        token = bearer_token(event)
        if token is None:
            return None
        verifier = _sign_in_verifier()
        if verifier is None:
            print("WARN: generate_answer cannot check the login, its settings are not set")
            return None
        try:
            role = caller_from_claims(verifier.verify(token)).role
        except (KeysUnavailable, TokenError) as e:
            # These messages are our own words and never quote the token.
            print(f"WARN: generate_answer login not accepted: {type(e).__name__}: {e}")
            return None
        return role if role in STEWARD_AND_ABOVE else None
    except Exception as e:
        print(f"WARN: generate_answer could not check the login: {type(e).__name__}")
        return None


_INITIAL_ANSWER_CACHE = AnswerCache()
_ORG_SEARCH_CACHE = OrganizationSearchCache()


def _verified_answer_cache_identity(event):
    """Return a verified caller identity for cache isolation.

    If identity cannot be verified, bypass caching without
    changing the endpoint's existing authentication behavior.
    """
    try:
        from services.cognito_token import bearer_token

        token = bearer_token(event)
        if token is None:
            return None

        verifier = _sign_in_verifier()
        if verifier is None:
            return None

        claims = verifier.verify(token)

        subject = claims.get("sub")
        issuer = claims.get("iss")

        if not isinstance(subject, str) or not subject.strip():
            return None

        if not isinstance(issuer, str) or not issuer.strip():
            return None

        return f"{issuer}:{subject}"

    except Exception:
        return None


# The web client posts the request object it already holds, and that object
# names its fields differently from our database columns: the Request Details
# page carries `id` for the request and the logged in user's `userDBid`, while
# the ml-api aggregator speaks `beneficiary_id`. Accepting the aliases costs
# nothing and stops a working payload being rejected over a naming difference.
_USER_ID_KEYS = (
    "user_id",
    "userId",
    "req_user_id",
    "beneficiary_id",
    "beneficiaryId",
    "userDBid",
)
_REQ_ID_KEYS = ("req_id", "request_id", "requestId", "id")

# Shown to the person when the request store cannot be read and there is no
# question we can answer without it. It says what is happening and what to do,
# and it names nothing about our infrastructure.
_STORE_FAILURE_MESSAGE = (
    "We could not load the details of this request just now, so there is "
    "nothing to summarise yet. Your request itself is safe and unchanged. "
    "Please try again in a few minutes."
)


def _first_present(body, keys):
    """Return the first non empty value among keys, or None."""
    for key in keys:
        value = body.get(key)
        if value not in (None, ""):
            return value
    return None


def _last_user_question(conversation_history):
    """The most recent thing the person actually asked, or None.

    The More Information chat appends the user's new question to
    `conversation_history` and sends nothing else, so on every turn after the
    first this is the real question and the request description is background.
    """
    if not isinstance(conversation_history, list):
        return None
    for message in reversed(conversation_history):
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = str(message.get("content") or "").strip()
        if content:
            return content
    return None


def _describe_additional_info(additional_info):
    """Flatten the request's additional-info answers into prompt context.

    The lookup has always joined `req_add_info` and its metadata, and the
    handler has always thrown the result away - the model was answering from
    the subject and description alone while the specifics the beneficiary
    actually filled in (household size, dates, documents held) sat unused in
    the row. Everything the request store gives us should reach the model.
    """
    if not isinstance(additional_info, list):
        return ""

    lines = []
    for entry in additional_info:
        if not isinstance(entry, dict):
            continue
        question = str(entry.get("question") or "").strip()
        answers = entry.get("answers")
        if not question or not isinstance(answers, list):
            continue
        values = [str(a).strip() for a in answers if str(a or "").strip()]
        if values:
            lines.append(f"- {question}: {', '.join(values)}")

    return "\n".join(lines)


def _parse_params(event):
    """Combine queryStringParameters and body parameter values.

    A body that is absent, malformed, or valid JSON that is not an object (a
    bare string or list) is ignored rather than raised: the query string alone
    is enough to answer, and an emergency lookup must not 500 because of a
    stray body.
    """
    params = dict(event.get("queryStringParameters") or {})
    body = event.get("body")
    if body and str(body).strip():
        try:
            parsed = json.loads(body) if isinstance(body, str) else body
        except (json.JSONDecodeError, TypeError, ValueError):
            parsed = None
        if isinstance(parsed, dict):
            params.update(parsed)
    return params


def _response(status_code, body):
    """Format Lambda response as API Gateway compatible JSON payload"""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        # The web client reads response.body.<field> directly, for example
        # body.categories and body.subject. These methods use non proxy
        # integration, so API Gateway returns this structure to the client as
        # is. Serialising body here turns it into a string and every one of
        # those reads becomes undefined.
        "body": body,
    }


AI_BUSY_CODE = "AI_BUSY"


def _busy_response(retry_after_seconds=None, **extra):
    """Every model is busy: answer fast and tell the client to try again.

    One shape for every service (#277), so the web client needs one check:
    statusCode 503 and body.code == "AI_BUSY". retry_after_seconds lives in the
    body because a Retry-After header does not reach the browser through non
    proxy integration. ``extra`` adds fields a caller still expects, such as
    organizations: [] for the org aggregator.
    """
    body = {
        "error": "AI service is busy",
        "code": AI_BUSY_CODE,
        "retryable": True,
        "retry_after_seconds": retry_after_seconds or DEFAULT_RETRY_AFTER_SECONDS,
    }
    body.update(extra)
    return _response(503, body)


def _proxy_response(status_code, body):
    """Response for methods that use Lambda PROXY integration.

    Proxy integration requires body to be a string; API Gateway returns that
    string to the client as the whole response. Emergency Contacts uses proxy
    because its page sends lat/lng from browser geolocation, and proxy is the
    only integration that passes query parameters and the caller IP through to
    the function. The other GenAI methods are non proxy and use _response.
    """
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body, ensure_ascii=False) if isinstance(body, (dict, list)) else body,
    }


def _log_handler_result(service, response, context, started):
    """Print one HANDLER_RESULT line: the status a handler really returned.

    Only our own constants go in (the service name, the status, and the `code`
    and `degraded` markers we set), never the request or the answer. Like
    token_usage, this is telemetry, so it must not fail a request.
    """
    try:
        # No response means the handler raised, which Lambda reports itself.
        response = response if isinstance(response, dict) else {}
        body = response.get("body")
        body = body if isinstance(body, dict) else {}
        print("HANDLER_RESULT " + json.dumps({
            "service": service,
            "status": response.get("statusCode"),
            "code": body.get("code"),
            "degraded": body.get("degraded"),
            "duration_ms": round((time.perf_counter() - started) * 1000),
            "request_id": getattr(context, "aws_request_id", None),
        }))
    except Exception as e:
        print(f"WARN: could not log the {service} result: {type(e).__name__}")


def _logs_result(service):
    """Log the outcome of every call to a non proxy handler (#386).

    With non proxy integration API Gateway answers 200 whatever statusCode
    says, so its 5xx metric and access logs never see a failure we return, and
    search_orgs is also invoked directly, with no gateway at all. This line is
    the only record of the real status. An invocation without one was killed
    before it finished, normally by the function's timeout.

    Emergency Contacts and Navbar Search don't need it: they use proxy
    integration, where the gateway passes the real status through.
    """
    def decorate(handler):
        @functools.wraps(handler)
        def logged(event, context):
            started = time.perf_counter()
            response = None
            try:
                response = handler(event, context)
                return response
            finally:
                _log_handler_result(service, response, context, started)
        return logged
    return decorate


# -------------------------------------------------------------
# Dedicated AWS Lambda Entry Point Handlers
# -------------------------------------------------------------

# 1. Predict Category
@_logs_result("predict_category")
def predict_category_handler(event, context):
    """AWS Lambda entry point for predict_category service"""
    from services.classification_service import predict_categories
    try:
        raw_body = event.get("body")
        if raw_body is None:
            # Scenario: No 'body' key exists at all. The event IS the data.
            body = event
        elif isinstance(raw_body, str):
            # Scenario: 'body' exists and is a stringified JSON
            body = json.loads(raw_body)
        else:
            # Scenario: 'body' exists and is already a dictionary
            body = raw_body

        # Handle API Gateway variations
        if isinstance(body, str):
            body = json.loads(body)

        deadline = _request_deadline(context)

        # Volunteer skills share this endpoint (issue #216). A request without
        # `mode` must behave exactly as it always has, so the branch is taken
        # only when a mode is actually given.
        mode = body.get("mode")
        if mode not in (None, ""):
            if isinstance(mode, str) and mode.strip().lower() == VOLUNTEER_SKILLS_MODE:
                return _suggest_skills_response(body, deadline_monotonic=deadline)
            return _response(
                400,
                {"error": "Unsupported mode", "supported_modes": [VOLUNTEER_SKILLS_MODE]},
            )

        description = body.get("description")

        if not description:
            return _response(400, {"error": "Description is required"})

        ranked_categories, token_usage = predict_categories(
            description, deadline_monotonic=deadline
        )

        # The client maps over body.categories reading category_name,
        # category_number, hierarchy and confidence, and derives its own display
        # label from category_name. Return the ranked objects unchanged.
        return _response(200, {"categories": ranked_categories, "token_usage": token_usage})

    except ModelChainBusy as e:
        # Every model is rate limited or timed out. Answer now so the screen
        # can fall back to the category picker (#277).
        print("ERROR: category prediction busy: every model is rate limited or timed out")
        return _busy_response(e.retry_after_seconds)
    except ModelChainExhausted as e:
        print(f"ERROR: category prediction model chain exhausted: {e}")
        return _response(
            502,
            {
                "error": "Category prediction failed",
                "code": "CATEGORY_PREDICTION_UNAVAILABLE",
            },
        )
    except Exception as e:
        # str(e) can quote the description, so neither the log nor the caller
        # gets it. The exception type is enough to find the failure.
        print(f"ERROR: category prediction failed: {type(e).__name__}")
        return _response(500, {"error": "Category prediction failed"})


# 1b. Suggest Volunteer Skills (predict_category with mode "volunteer_skills")
VOLUNTEER_SKILLS_MODE = "volunteer_skills"


def _suggest_skills_response(body, *, deadline_monotonic: float | None = None):
    """Suggest skill categories for a parsed request body.

    The description is the volunteer's own account of themselves, and the
    `evidence` quotes in the result are copied from it. Neither is logged, and
    nor is the `session`, which carries earlier descriptions: only the body's
    keys, the description's length and the number of session entries.
    """
    from services.skill_suggestion_service import MAX_DESCRIPTION_CHARS, suggest_skills, suggest_skills_for_session
    try:
        description = body.get("description")
        if not isinstance(description, str) or not description.strip():
            return _response(400, {"error": "Description is required"})
        description = description.strip()[:MAX_DESCRIPTION_CHARS]

        session = body.get("session")
        session_entries = session.get("entries") if isinstance(session, dict) else None
        print(
            "LOG: suggest_skills invoked, body keys:", sorted(body.keys()),
            "description_chars:", len(description),
            "session_entries:", len(session_entries) if isinstance(session_entries, list) else 0,
        )

        # Same item fields the client already reads for help requests, plus
        # `evidence` and `explanation`. Every category_number is a selectable
        # leaf. The client sends `session` back unchanged on its next call.
        return _response(
            200,
            suggest_skills_for_session(
                description,
                session,
                suggest=suggest_skills,
                deadline_monotonic=deadline_monotonic,
            ),
        )

    except ModelChainBusy as e:
        print("ERROR: suggest_skills busy: every model is rate limited or timed out")
        return _busy_response(e.retry_after_seconds)
    except ModelChainExhausted:
        # The exception text names only the operation, but it is not needed:
        # the model chain has already logged each provider failure.
        print("ERROR: suggest_skills model chain exhausted")
        return _response(
            502,
            {
                "error": "Skill suggestion failed",
                "code": "SKILL_SUGGESTION_UNAVAILABLE",
            },
        )
    except Exception as e:
        # Only the type: a message here could quote the volunteer's text.
        print(f"ERROR: suggest_skills failed: {type(e).__name__}")
        return _response(500, {"error": "Skill suggestion failed"})


@_logs_result("suggest_skills")
def suggest_skills_handler(event, context):
    """AWS Lambda entry point for volunteer skill suggestions.

    The web app reaches this through predict_category_api with
    `"mode": "volunteer_skills"`. This entry point exists so the router can
    name it directly, and so it can move to its own Lambda without code
    changes.
    """
    try:
        body = _parse_event_body(event)
        if isinstance(body, str):
            body = json.loads(body)
    except (json.JSONDecodeError, TypeError, ValueError):
        return _response(400, {"error": "Request body is not valid JSON"})
    if not isinstance(body, dict):
        return _response(400, {"error": "Request body must be a JSON object"})
    return _suggest_skills_response(
        body, deadline_monotonic=_request_deadline(context)
    )


# 2. More Organizations (Search Orgs)
@_logs_result("search_orgs")
def search_orgs_handler(event, context):
    """AWS Lambda entry point for search_orgs service.

    Also the AI half of the Request Details Organizations tab: the data team's
    saayam-org-aggregator invokes this function directly behind
    v1/ml/orgAggregatorList and reads payload["body"]["organizations"], which
    is why the body stays an object and the field names are a contract. See
    issue #170.
    """
    from utils.search_orgs import OrganizationSearchBusy, OrganizationSearchError, find_organizations
    try:
        raw_body = event.get("body")
        if isinstance(raw_body, str):
            # API Gateway -> body is a JSON string
            body = json.loads(raw_body)
        else:
            # Direct invoke / raw JSON -> event itself is the body
            body = event

        subject = body.get("subject")
        description = body.get("description")
        location = body.get("location")
        # The aggregator already resolves a category for its database half.
        # When it passes one through we use it to seed the causes column.
        category = body.get("category")

        if not description or not str(description).strip():
            return _response(400, {"error": "Description is required"})
        if not subject or not str(subject).strip():
            subject = ""
        if not location or not str(location).strip():
            location = "United States"
            print("No location provided, defaulting to United States")

        # Share identical searches for direct aggregator calls (#277).
        # Verified callers retain their own cache scope.
        cache_key = None

        try:
            caller_identity = _verified_answer_cache_identity(event) or "shared"

            cache_key = build_org_search_cache_key(
                caller_scope=caller_identity,
                subject=subject,
                description=description,
                location=location,
                category=category,
            )

            cached_result = _ORG_SEARCH_CACHE.get(cache_key)

            if cached_result is not None:
                logger.info("org_search_cache status=hit")
                return _response(200, cached_result)

            logger.info("org_search_cache status=miss")

        except Exception:
            cache_key = None
            logger.info("org_search_cache status=bypass reason=cache_error")

        orgs = find_organizations(
            subject=subject,
            description=description,
            location=location,
            category=category,
        )

        if cache_key is not None:
            try:
                _ORG_SEARCH_CACHE.put(cache_key, orgs)
            except Exception:
                logger.info("org_search_cache status=store_failed")

        return _response(200, orgs)

    except OrganizationSearchBusy as e:
        # Every provider is rate limited or timed out (#277). Keep
        # organizations: [] because the aggregator reads that field.
        print("ERROR: organization search busy: every provider is rate limited or timed out")
        return _busy_response(e.retry_after_seconds, organizations=[])
    except OrganizationSearchError as e:
        # Every provider failed. The caller needs to know this is a provider
        # outage rather than a bad request, and the detail belongs in
        # CloudWatch rather than in a response the aggregator forwards.
        print(f"ERROR: organization search failed on every provider: {e}")
        return _response(
            502,
            {"error": "Organization search failed", "code": "ORG_SEARCH_UNAVAILABLE",
             "organizations": []},
        )
    except Exception as e:
        print(f"ERROR: search_orgs failed: {type(e).__name__}: {e}")
        return _response(500, {"error": "Organization search failed", "organizations": []})


# 3. Emergency Contacts
def emergency_contacts_handler(event, context):
    """AWS Lambda entry point for emergency_contacts service"""
    from services.emergency import get_emergency_services
    try:
        # Proxy integration gives us the query string and the caller IP, so a
        # call with no parameters is resolved from the IP rather than guessed.
        client_ip = get_client_ip(event)
        params = _parse_params(event)
        result = get_emergency_services(params, client_ip)
        return _proxy_response(result["status"], result["body"])
    except Exception as e:
        # This method is on PROXY integration, so the error path has to use the
        # proxy shape too. Returning an object body here made API Gateway reject
        # the response and the page saw a 502 with no diagnosis - the failure
        # mode reported in issue #146. The detail goes to CloudWatch rather than
        # to the caller. Logged rather than printed: Lambda turns each printed
        # line into a log event of its own, while a logged record, traceback
        # included, stays one event that carries the request ID.
        logger.exception("emergency_contacts failed: %s", type(e).__name__)
        return _proxy_response(500, {"error": "Emergency services lookup failed"})


class _MemoryRequestRejected(Exception):
    """A session-memory error the caller must see, with its HTTP status.

    Defined here, not in services/, so generate_answer_handler can catch it
    without importing the memory modules on requests where the demo is off.
    """

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _local_session_memory(body, conversation_history):
    """Retrieve session memory for the local SQLite demo only."""

    if os.getenv("SAAYAM_SESSION_MEMORY_DEMO") != "1":
        return None

    # A local SQLite file is not safe as shared Lambda persistence.
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("AWS_EXECUTION_ENV"):
        return None

    session_id = body.get("session_id")

    if session_id is None:
        return None

    if (
        not isinstance(session_id, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", session_id)
    ):
        raise _MemoryRequestRejected(400, "Invalid session memory request")

    if conversation_history is None:
        return None

    # Lazy imports preserve behavior for unrelated Lambda services.
    from services.memory_validation import InvalidMemoryRequest
    from services.sqlite_memory_store import SQLiteMemoryStore, SessionDeleted
    from services.session_memory import update_session_memory
    from services.memory_summarizer import summarize_memory

    try:
        db_path = Path(
            os.getenv(
                "SAAYAM_MEMORY_SQLITE_PATH",
                ".local/session_memory.db",
            )
        )

        db_path.parent.mkdir(parents=True, exist_ok=True)

        store = SQLiteMemoryStore(db_path)

        memory, _ = update_session_memory(
            store,
            session_id,
            conversation_history,
            summarize_memory,
        )

    except SessionDeleted:
        raise _MemoryRequestRejected(410, "Session deleted. Start a new session.")

    except InvalidMemoryRequest:
        raise _MemoryRequestRejected(400, "Invalid session memory request")

    except Exception as e:
        # Memory is optional context. A model chain outage, a broken route,
        # a VersionConflict from two tabs on one session or a locked SQLite
        # file costs the answer its memory, not the answer itself.
        print(
            "WARNING: generate_answer session memory unavailable, "
            f"answering without it: {type(e).__name__}: {e}"
        )
        return None

    return memory or None

def _local_memory_controls_store():
    """Return the SQLite demo store only outside AWS Lambda."""
    if os.getenv("SAAYAM_SESSION_MEMORY_DEMO") != "1":
        return None

    if os.getenv("AWS_LAMBDA_FUNCTION_NAME") or os.getenv("AWS_EXECUTION_ENV"):
        return None

    from services.sqlite_memory_store import SQLiteMemoryStore

    db_path = Path(
        os.getenv(
            "SAAYAM_MEMORY_SQLITE_PATH",
            ".local/session_memory.db",
        )
    )

    return SQLiteMemoryStore(db_path)


def local_memory_controls_handler(event, context):
    """Local-only, non-routed handler for viewing or deleting memory."""
    try:
        # The store constructor creates directories and opens SQLite, so a bad
        # SAAYAM_MEMORY_SQLITE_PATH must land in the 503 branch below.
        store = _local_memory_controls_store()
    except Exception:
        return _response(
            503,
            {"error": "Memory controls temporarily unavailable"},
        )

    if store is None:
        return _response(404, {"error": "Memory controls unavailable"})

    try:
        body = _parse_event_body(event)

        if not isinstance(body, dict):
            raise ValueError("Invalid request")

        session_id = body.get("session_id")
        action = body.get("action")

        if not isinstance(session_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{8,128}", session_id
        ):
            raise ValueError("Invalid session identifier")

        if action == "view":
            state, _ = store.load(session_id)

            return _response(
                200,
                {
                    "session_id": session_id,
                    "memory": state.get("memory", ""),
                },
            )

        if action == "delete":
            store.delete(session_id)

            return _response(
                200,
                {
                    "message": "Session memory deleted",
                    "new_session_required": True,
                },
            )

        return _response(400, {"error": "Unsupported memory action"})

    except ValueError as error:
        from services.sqlite_memory_store import SessionDeleted

        if isinstance(error, SessionDeleted):
            return _response(
                410,
                {"error": "Session deleted. Start a new session."},
            )

        return _response(400, {"error": "Invalid memory request"})

    except Exception:
        return _response(
            503,
            {"error": "Memory controls temporarily unavailable"},
        )

# 4. Generate Answer
@_logs_result("generate_answer")
def generate_answer_handler(event, context):
    """AWS Lambda entry point for generate_answer service.

    The database is a source of the request text, not a precondition. A caller
    that already holds the subject and description - the Request Details page
    does - is answered without touching Postgres. The req_id lookup fills in
    only what the caller did not send.

    The lookup matches the people a request belongs to. Stewards, Admins and
    Super Admins can also ask about anyone's request, once their login has been
    checked.
    """
    from utils.categories import help_categories
    from utils.generate_answer_service import generate_ai_answer
    # The description carries health, housing and financial detail and the
    # headers carry the caller's token, so log the shape of the payload and
    # never its content.
    try:
        body = _parse_event_body(event)
    except (json.JSONDecodeError, TypeError, ValueError) as e:
        print(f"ERROR: generate_answer could not parse the body: {type(e).__name__}")
        return _response(400, {"error": "Request body is not valid JSON"})

    if not isinstance(body, dict):
        return _response(400, {"error": "Request body must be a JSON object"})

    print("LOG: generate_answer invoked, body keys:", sorted(body.keys()))

    try:
        subject = str(body.get("subject") or "").strip()
        description = str(body.get("description") or "").strip()
        location = body.get("location")
        category = body.get("category")

        # Anything that is not a list of messages is dropped rather than passed
        # through to the model.
        conversation_history = body.get("conversation_history")
        if not isinstance(conversation_history, list):
            conversation_history = None

        user_id = _first_present(body, _USER_ID_KEYS)
        req_id = _first_present(body, _REQ_ID_KEYS)

        # The chat sends the person's newest question inside the history and
        # nothing else, so this is what they are actually waiting on an answer
        # to. It is also the one piece of context that survives a request store
        # that cannot be read.
        follow_up = _last_user_question(conversation_history)

        source = "request"
        degraded_from = None
        additional_info = ""

        if not subject or not description:
            has_identifiers = bool(user_id and req_id)
            data = _lookup_request(str(user_id), str(req_id)) if has_identifiers else {}

            # The login matters only when the request isn't the caller's own,
            # so everyone else is answered exactly as before.
            if req_id and (not has_identifiers or data.get("error_kind") == "not_found"):
                staff_role = _verified_staff_role(event)
                if staff_role:
                    print(f"LOG: generate_answer reading any owner's request for a verified {staff_role}")
                    has_identifiers = True
                    data = _lookup_request(None, str(req_id), any_owner=True)

            if not has_identifiers:
                if not follow_up:
                    return _response(
                        400,
                        {
                            "error": (
                                "Provide either subject and description, or "
                                "user_id and req_id to look them up"
                            )
                        },
                    )
                degraded_from = "REQUEST_OWNER_MISSING"
            elif data.get("error") and data.get("error_kind") == "not_found":
                if not follow_up:
                    return _response(
                        404,
                        {"error": "No request found for the given user_id and req_id"},
                    )
                degraded_from = "REQUEST_NOT_FOUND"
            elif err := data.get("error"):
                if data.get("error_kind") == "schema_mismatch":
                    # Our SQL no longer matches the database - a table or
                    # column was renamed underneath us. That is our defect, and
                    # no amount of retrying resolves it, so it must not be
                    # dressed up as a transient outage. This is the alarm that
                    # says a schema change landed without us.
                    print(
                        "ERROR: generate_answer request lookup does not match "
                        f"the database schema: {err}"
                    )
                    failure = (
                        500,
                        "Request store schema mismatch",
                        "REQUEST_STORE_SCHEMA_MISMATCH",
                        False,
                    )
                else:
                    # The driver's message names the host, database, user and
                    # sslmode. It belongs in CloudWatch, not in the browser. A
                    # store that is down is retryable, which 502 does not say.
                    print(f"ERROR: generate_answer request lookup failed: {err}")
                    failure = (
                        503,
                        "Request store is unavailable, please retry",
                        "REQUEST_STORE_UNAVAILABLE",
                        True,
                    )

                if follow_up:
                    degraded_from = failure[2]
                else:
                    status, message, code, retryable = failure
                    return _response(
                        status,
                        {
                            "error": message,
                            "code": code,
                            "retryable": retryable,
                            # Presentable text for clients that surface
                            # something to the person rather than a raw status.
                            # Deliberately not called `answer`: it is never
                            # advice and must never be rendered as any.
                            "message": _STORE_FAILURE_MESSAGE,
                        },
                    )
            else:
                source = "database"
                subject = subject or str(data.get("req_subj") or "").strip()
                description = description or str(data.get("req_desc") or "").strip()
                location = location or data.get("req_loc")
                if not category:
                    category = help_categories.get(str(data.get("req_cat_id")))
                additional_info = _describe_additional_info(data.get("additional_info"))

        if degraded_from:
            subject = subject or follow_up[:120]
            description = follow_up
            source = "conversation"
            print(f"WARN: generate_answer answering from conversation: {degraded_from}")

        if not description:
            return _response(400, {"error": "description is required and was empty"})
        if not subject:
            return _response(400, {"error": "subject is required and was empty"})

        category = str(category).strip() if category else "General"

        # Everything the request store gave us goes to the model. The
        # additional-info join has been running on every lookup since this
        # endpoint was written and its result was never read.
        if additional_info:
            description = (
                f"{description}\n\n"
                f"Additional details provided with this request:\n{additional_info}"
            )
        # Only a client error in the memory lookup may answer 400. A ValueError
        # raised while generating the answer - "Gemini client not initialized"
        # when Groq has already failed - is a provider outage, not a bad
        # request, and server-side memory failures degrade to no memory.
        try:
            memory_context = _local_session_memory(
                body,
                conversation_history,
            )

        except _MemoryRequestRejected as rejected:
            return _response(rejected.status, {"error": rejected.message})

        try:
            answer_kwargs = {
                "category": category,
                "subject": subject,
                "description": description,
                "location": location,
                "gender": body.get("gender"),
                "age": body.get("age"),
                "conversation_history": conversation_history,
            }

            if memory_context:
                answer_kwargs["memory_context"] = memory_context

            cache_key = None

            answer = None
            cache_hit = False

            # Cache only initial, non-degraded answers with no
            # conversation history or session memory.
            if (
                req_id
                and not conversation_history
                and not memory_context
                and not degraded_from
            ):
                caller_identity = _verified_answer_cache_identity(event)

                if caller_identity:
                    try:
                        cache_key = build_answer_cache_key(
                            request_id=str(req_id),
                            caller_identity=caller_identity,
                            category=category,
                            subject=subject,
                            description=description,
                            location=location,
                            gender=body.get("gender"),
                            age=body.get("age"),
                        )

                        answer = _INITIAL_ANSWER_CACHE.get(cache_key)
                        cache_hit = answer is not None
                        logger.info(
                            "initial_answer_cache status=%s",
                            "hit" if cache_hit else "miss",
                        )

                    except Exception as e:
                        cache_key = None
                        print(
                            "WARN: initial answer cache lookup failed: "
                            f"{type(e).__name__}"
                        )
            if cache_key is None:
                logger.info("initial_answer_cache status=bypass")

            if answer is None:
                answer = generate_ai_answer(**answer_kwargs)
        except ModelChainBusy as e:
            # Every model is rate limited or timed out (#277). The chat shows
            # "busy, try again" instead of an empty reply.
            print("ERROR: generate_answer busy: every model is rate limited or timed out")
            return _busy_response(e.retry_after_seconds)
        except Exception as e:
            # Reporting a model failure as a 200 whose answer is the string
            # "Error: Failed to generate answer" hid Groq outages and retired
            # model ids from every metric and rendered the error to the
            # beneficiary as if it were advice.
            print(f"ERROR: generate_answer generation failed: {type(e).__name__}: {e}")
            return _response(
                502,
                {"error": "Answer generation failed", "code": "ANSWER_GENERATION_FAILED"},
            )

        if not answer or not str(answer).strip():
            print("ERROR: generate_answer generation returned an empty answer")
            return _response(
                502,
                {"error": "Answer generation returned no content", "code": "ANSWER_EMPTY"},
            )

        if cache_key is not None and not cache_hit:
            try:
                _INITIAL_ANSWER_CACHE.put(cache_key, answer)
            except Exception as e:
                print(f"WARN: initial answer cache write failed: {type(e).__name__}")

        # source tells the caller whether the text came from the request row or
        # from the payload, which is what makes a degraded run legible.
        payload = {"answer": answer, "source": source}
        if degraded_from:
            # Named, not hidden: a dashboard can count these, and a client can
            # tell the person the reply is general rather than tailored to
            # their request. The key is absent on a healthy call, so nothing
            # that does not care about it has to change.
            payload["degraded"] = degraded_from
        return _response(200, payload)

    except Exception as e:
        print(f"ERROR: generate_answer failed: {type(e).__name__}: {e}")
        return _response(500, {"error": "Answer generation failed"})


# 5. Generate Subject
@_logs_result("generate_subject")
def generate_subject_handler(event, context):
    """AWS Lambda entry point for generate_subject service"""
    # Imported here, not at module scope: all five functions share this file,
    # and a cold start should load only the service it serves (#322).
    from utils.subject_generator import generate_subject_from_description
    # The event carries the user's free text description and the request headers.
    # Help request descriptions routinely contain health, housing and financial
    # details, and the headers carry the caller's authorization token, so the
    # event is never logged. Log only the shape of the payload.
    print("LOG: generate_subject invoked, event keys:", sorted(event.keys()))

    try:
        raw_body = event.get("body")
        if raw_body is None:
            # Scenario: No 'body' key exists at all. The event IS the data.
            body = event
        elif isinstance(raw_body, str):
            # Scenario: 'body' exists and is a stringified JSON
            body = json.loads(raw_body)
        else:
            # Scenario: 'body' exists and is already a dictionary
            body = raw_body

        description = body.get("description")
        max_length = 70

        # Validate description
        if not description:
            return _response(400, {"error": "Description is required"})

        subject = generate_subject_from_description(
            description=description,
            max_length=max_length
        )

        return _response(200, {
            "subject": subject,
            "max_length": max_length,
            "description_length": len(description)
        })

    except ModelChainBusy as e:
        # Every model is rate limited or timed out (#277). The web client
        # already falls back to its own subject when body.subject is missing.
        print("ERROR: generate_subject busy: every model is rate limited or timed out")
        return _busy_response(e.retry_after_seconds)
    except Exception as e:
        return _response(500, {"error": str(e)})


# 6. Navbar Search (#273)
_NAVBAR_SEARCH_STORE = None


def _navbar_search_store():
    """The search's database reads, kept for the life of the container so its
    connections are reused. Built on first use: no other service imports the
    database driver."""
    global _NAVBAR_SEARCH_STORE
    if _NAVBAR_SEARCH_STORE is None:
        from services.search_store import PostgresSearchStore

        _NAVBAR_SEARCH_STORE = PostgresSearchStore()
    return _NAVBAR_SEARCH_STORE


def navbar_search_handler(event, context):
    """AWS Lambda entry point for the navbar search.

    The caller's role comes from the Cognito ID token in the Authorization
    header, once its signature is checked. Nothing in requestContext is
    trusted: through a non-proxy method the whole event is the caller's JSON.
    The route needs PROXY integration so the header reaches this function.
    No token, or one that fails the check, gets 401. Parameters, in the query
    string or the body: `q`, the text, and `mode`, "results" (default) on
    Enter or "suggest" while typing.

    The search modules are imported here, not at the top of this file, so a
    problem in them can only affect this route.
    """
    try:
        from services.caller import caller_from_claims
        from services.cognito_token import KeysUnavailable, TokenError, bearer_token
        from services.navbar_search import search
        from services.search_service import InvalidQuery

        token = bearer_token(event)
        if token is None:
            return _proxy_response(401, {"error": "Sign in to search"})
        verifier = _sign_in_verifier()
        if verifier is None:
            logger.error("navbar_search: the sign-in check is not set up")
            return _proxy_response(503, {"error": "Search is not available yet"})
        try:
            caller = caller_from_claims(verifier.verify(token))
        except TokenError:
            return _proxy_response(401, {"error": "Sign in to search"})
        except KeysUnavailable:
            return _proxy_response(503, {"error": "Search is busy, try again"})
        params = _parse_params(event)
        text = params.get("q", params.get("query"))
        mode = str(params.get("mode") or "results").lower().strip()
        try:
            result = search(text, caller, _navbar_search_store(), mode=mode)
        except InvalidQuery as e:
            return _proxy_response(400, {"error": str(e)})
        return _proxy_response(200, result)
    except Exception as e:
        # Only the class name: an exception message could quote the search
        # text, and search text is never stored.
        logger.error("navbar_search failed: error=%s", type(e).__name__)
        return _proxy_response(500, {"error": "Search failed"})


# -------------------------------------------------------------
# Unified Entry Point (Fallback routing)
# -------------------------------------------------------------

def _without_routing_key(event, service):
    """The event minus the router's own `service` selector.

    Emergency Contacts reads `service` as the emergency service to look up
    (police, ambulance, ...). Routed through here it received the selector
    instead, looked for a service called "emergency_contacts" and answered
    404 to every request. The selector belongs to the router and stops here.
    Only a `service` equal to the routed name is removed, so a caller that
    routes in the query string can still ask for `{"service": "police"}` in
    the body.
    """
    event = dict(event)

    query = dict(event.get("queryStringParameters") or {})
    if str(query.get("service", "")).lower().strip() == service:
        del query["service"]
        event["queryStringParameters"] = query or None

    raw_body = event.get("body")
    body = raw_body
    if isinstance(raw_body, str):
        try:
            body = json.loads(raw_body)
        except (json.JSONDecodeError, ValueError):
            body = None
    if isinstance(body, dict) and str(body.get("service", "")).lower().strip() == service:
        body = {k: v for k, v in body.items() if k != "service"}
        event["body"] = json.dumps(body) if isinstance(raw_body, str) else body

    return event


def lambda_handler(event, context):
    """
    Unified Lambda handler that routes requests to appropriate service.
    Supports: predict_category, suggest_skills, generate_subject, generate_answer, emergency_contacts, search_orgs, navbar_search
    """
    service = None
    try:
        # Check if service is specified in query parameters or body
        q_params = event.get("queryStringParameters") or {}
        service = q_params.get("service")

        # A body that will not parse must not become a 500. The router reads the
        # body only to discover which service was asked for, so a malformed one
        # is a client error - and when the query string already named the
        # service, the body is not the router's problem at all: the routed
        # handler reports it in its own, more specific error contract.
        try:
            body = _parse_event_body(event)
        except (json.JSONDecodeError, TypeError, ValueError):
            if not service:
                return _response(400, {"error": "Request body is not valid JSON"})
            body = None

        if not service:
            service = body.get("service", "predict_category") if isinstance(body, dict) else "predict_category"

        service = str(service).lower().strip()

        # Route to appropriate handler
        if service == "predict_category":
            return predict_category_handler(event, context)
        elif service == "suggest_skills":
            return suggest_skills_handler(event, context)
        elif service == "generate_subject":
            return generate_subject_handler(event, context)
        elif service == "generate_answer":
            return generate_answer_handler(event, context)
        elif service == "emergency_contacts":
            return emergency_contacts_handler(_without_routing_key(event, service), context)
        elif service in ["search_orgs", "search_org", "find_nonprofits"]:
            return search_orgs_handler(event, context)
        elif service == "navbar_search":
            return navbar_search_handler(event, context)
        else:
            return _response(400, {"error": f"Unknown service: {service}. Supported: predict_category, suggest_skills, generate_subject, generate_answer, emergency_contacts, search_orgs, navbar_search"})

    except Exception as e:
        # str(e) put the raw exception text in the response. Provider and driver
        # messages quote the API key, the host and the connection string, so
        # this path could hand a caller a credential. The detail belongs in
        # CloudWatch; the caller gets a status and nothing it could not have
        # worked out for itself.
        print(f"ERROR: routing failed for service {service!r}: {type(e).__name__}: {e}")
        # emergency_contacts is the one service behind PROXY integration, and a
        # proxy method rejects an object body with a 502, which is the failure
        # reported in issue #146. Match the shape the routed service would have
        # used.
        if service == "emergency_contacts":
            return _proxy_response(500, {"error": "Emergency services lookup failed"})
        if service == "navbar_search":
            return _proxy_response(500, {"error": "Search failed"})
        return _response(500, {"error": "Request failed"})
