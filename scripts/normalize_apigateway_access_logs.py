"""Whitelist API Gateway JSON access logs into #260's safe availability schema.

Requires an operator-verified API/route mapping. Does not make AWS calls.
Run as: python -m scripts.normalize_apigateway_access_logs
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from scripts.endpoint_availability import (
    ENDPOINTS,
    ObservationError,
    ensure_distinct_output,
    parse_observation,
)


def load_routes(path: Path) -> dict[str, str]:
    try:
        routes = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ObservationError(f"route map is not valid JSON: {exc}") from exc
    if not isinstance(routes, dict) or not routes:
        raise ObservationError("route map must be a non-empty JSON object")
    for key, endpoint in routes.items():
        if not isinstance(key, str) or "|" not in key or not key.strip():
            raise ObservationError(f"invalid route map key {key!r}: use 'api-id|METHOD /route'")
        if endpoint not in ENDPOINTS:
            raise ObservationError(f"route {key!r} has unrecognized logical endpoint {endpoint!r}")
        if key.endswith("|$default"):
            raise ObservationError("$default route cannot be assumed to identify a logical endpoint")
    return routes


def _string(value: dict[str, Any], key: str, line: int) -> str:
    v = value.get(key)
    if not isinstance(v, str) or not v.strip() or v.strip() == "-":
        raise ObservationError(f"line {line}: {key} must be nonblank and not a placeholder")
    return v.strip()


def _request_id(raw: dict[str, Any], line: int) -> str:
    """Prefer a usable extended ID, falling back only when it is missing."""
    for key in ("extendedRequestId", "requestId"):
        value = raw.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            raise ObservationError(f"line {line}: {key} must be a string")
        value = value.strip()
        if value and value != "-":
            return value
    raise ObservationError(f"line {line}: API request ID is required (not a placeholder)")


def normalize_record(raw: Any, routes: dict[str, str], line: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ObservationError(f"line {line}: expected a JSON object")
    api_id = _string(raw, "apiId", line)
    stage = _string(raw, "stage", line)
    request_id = _request_id(raw, line)

    if isinstance(raw.get("routeKey"), str) and raw["routeKey"].strip():
        route = raw["routeKey"].strip()
        if route == "$default":
            raise ObservationError(
                f"line {line}: $default route cannot distinguish services without app-level routing"
            )
    else:
        route = f'{_string(raw, "httpMethod", line)} {_string(raw, "resourcePath", line)}'
    lookup = f"{api_id}|{route}"
    if lookup not in routes:
        raise ObservationError(
            f"line {line}: unmapped deployed route {lookup!r}; "
            "do not silently omit requests"
        )

    millis = raw.get("requestTimeEpoch")
    if isinstance(millis, bool) or not isinstance(millis, (str, int)):
        raise ObservationError(f"line {line}: requestTimeEpoch is required in milliseconds")
    try:
        if not str(millis).isdigit():
            raise ValueError("not integer milliseconds")
        timestamp = datetime.fromtimestamp(int(millis) / 1000, tz=timezone.utc)
    except (ValueError, OverflowError, OSError) as exc:
        raise ObservationError(f"line {line}: invalid requestTimeEpoch") from exc

    status = raw.get("status")
    if isinstance(status, str) and status.isdigit():
        status = int(status)

    # Only pass explicitly reviewed classifications. Unknown 429 will be
    # rejected by parse_observation rather than silently excluded.
    output: dict[str, Any] = {
        "api_id": api_id,
        "request_id": request_id,
        "stage": stage,
        "endpoint": routes[lookup],
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "status": status,
    }
    if "origin_429" in raw:
        output["origin_429"] = raw["origin_429"]
    if "degraded" in raw:
        output["degraded"] = raw["degraded"]
    parse_observation(output, line)
    return output


def normalize_jsonl(source: Path, destination: Path, routes: dict[str, str]) -> int:
    ensure_distinct_output(destination, source)
    # Validate all observations before publishing output; a partial output
    # could otherwise be mistaken for a complete export.
    sanitized: list[str] = []
    try:
        for line, raw in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
            if not raw.strip():
                continue
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ObservationError(f"line {line}: invalid JSON ({exc.msg})") from exc
            sanitized.append(json.dumps(normalize_record(obj, routes, line), sort_keys=True))
        destination.write_text("\n".join(sanitized) + ("\n" if sanitized else ""), encoding="utf-8")
    except OSError as exc:
        raise ObservationError(f"could not read/write files: {exc}") from exc
    return len(sanitized)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--routes", type=Path, required=True, help="Approved apiId|route -> endpoint JSON")
    parser.add_argument("--output", type=Path, required=True, help="Sanitized JSONL for endpoint_availability")
    args = parser.parse_args(argv)
    try:
        ensure_distinct_output(args.output, args.input, args.routes)
        count = normalize_jsonl(args.input, args.output, load_routes(args.routes))
    except (ObservationError, OSError) as exc:
        parser.exit(2, f"normalization failed: {exc}\n")
    print(f"Normalized {count} API requests (local file only; completeness not verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
