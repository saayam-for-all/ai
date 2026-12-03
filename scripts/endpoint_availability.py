"""Offline weekly endpoint-availability report for Saayam issue #260.

Consumes normalized, sanitized API Gateway request observations (JSON Lines).
This script does not query AWS, deploy alarms, or establish data completeness.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
from typing import Any, Iterable


ENDPOINTS = (
    "predict_category",
    "generate_subject",
    "generate_answer",
    "search_orgs",
    "emergency_contacts",
)

_ALLOWED_KEYS = frozenset(
    {"api_id", "request_id", "stage", "endpoint", "timestamp", "status", "origin_429", "degraded"}
)


class ObservationError(ValueError):
    """Input cannot be safely interpreted as a request observation."""


@dataclass(frozen=True)
class Observation:
    api_id: str
    request_id: str
    stage: str
    endpoint: str
    timestamp: datetime
    status: int
    origin_429: str | None = None
    degraded: bool = False


@dataclass
class Counts:
    observed: int = 0
    successes: int = 0
    server_failures: int = 0
    caller_4xx: int = 0
    degraded_success_responses: int = 0

    @property
    def eligible(self) -> int:
        return self.successes + self.server_failures

    @property
    def availability_percent(self) -> float | None:
        if self.eligible == 0:
            return None
        return 100.0 * self.successes / self.eligible


def parse_observation(value: Any, line_no: int) -> Observation:
    prefix = f"line {line_no}"
    if not isinstance(value, dict):
        raise ObservationError(f"{prefix}: expected JSON object")
    unknown = sorted(set(value) - _ALLOWED_KEYS)
    if unknown:
        raise ObservationError(
            f"{prefix}: unexpected fields {unknown}; supply sanitized data only"
        )

    for key in ("api_id", "request_id", "stage", "endpoint", "timestamp"):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ObservationError(f"{prefix}: {key} must be a nonblank string")

    for key in ("api_id", "request_id", "stage"):
        if value[key].strip() == "-":
            raise ObservationError(f"{prefix}: {key} must not be a placeholder")

    if value["endpoint"] not in ENDPOINTS:
        raise ObservationError(
            f"{prefix}: unrecognized endpoint {value['endpoint']!r}; "
            "verify the deployed route mapping"
        )

    status = value.get("status")
    if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
        raise ObservationError(f"{prefix}: status must be an HTTP integer 100..599")

    try:
        timestamp = datetime.fromisoformat(value["timestamp"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise ObservationError(f"{prefix}: invalid ISO 8601 timestamp") from exc
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ObservationError(f"{prefix}: timestamp requires a timezone offset")
    timestamp = timestamp.astimezone(timezone.utc)

    origin_429 = value.get("origin_429")
    if status == 429:
        if origin_429 not in ("caller", "server"):
            raise ObservationError(
                f"{prefix}: HTTP 429 needs reviewed origin_429='caller' or 'server'"
            )
    elif origin_429 is not None:
        raise ObservationError(f"{prefix}: origin_429 is only allowed with status 429")

    degraded = value.get("degraded", False)
    if not isinstance(degraded, bool):
        raise ObservationError(f"{prefix}: degraded must be a boolean")
    if degraded and not 200 <= status <= 299:
        raise ObservationError(f"{prefix}: degraded only applies to 2xx responses")
    if 100 <= status <= 199 or 300 <= status <= 399:
        raise ObservationError(
            f"{prefix}: status {status} needs an approved 1xx/3xx counting policy"
        )

    return Observation(
        api_id=value["api_id"].strip(),
        request_id=value["request_id"].strip(),
        stage=value["stage"].strip(),
        endpoint=value["endpoint"],
        timestamp=timestamp,
        status=status,
        origin_429=origin_429,
        degraded=degraded,
    )


def read_jsonl(path: Path) -> list[Observation]:
    observations = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ObservationError(f"line {line_no}: invalid JSON: {exc.msg}") from exc
        observations.append(parse_observation(value, line_no))
    return observations


def summarize(
    observations: Iterable[Observation],
    *,
    stage: str,
    week_start: date,
) -> dict[str, Counts]:
    """Summarize a UTC Mon-Sun window, rejecting conflicting/dangerous inputs.

    Count identical observations once per (api_id, stage, request_id).
    A different endpoint or outcome for the same request is a conflict.
    """
    if not stage.strip():
        raise ObservationError("stage must not be blank")
    if week_start.weekday() != 0:
        raise ObservationError("week_start must be a Monday (UTC)")
    window_start = datetime.combine(week_start, time.min, tzinfo=timezone.utc)
    window_end = window_start + timedelta(days=7)
    counts = {endpoint: Counts() for endpoint in ENDPOINTS}
    seen: dict[tuple[str, str, str], Observation] = {}

    for observation in observations:
        if observation.stage != stage:
            raise ObservationError(
                f"mixed stages: expected {stage!r}, got {observation.stage!r} "
                f"for request {observation.request_id!r}"
            )
        if not window_start <= observation.timestamp < window_end:
            # Other weeks may be present in an exported log file.
            continue
        key = (observation.api_id, observation.stage, observation.request_id)
        if key in seen:
            if seen[key] != observation:
                raise ObservationError(
                    f"conflicting observations for api_id/stage/request_id {key!r}"
                )
            continue
        seen[key] = observation
        c = counts[observation.endpoint]
        c.observed += 1
        if 200 <= observation.status <= 299:
            if observation.degraded:
                c.server_failures += 1
                c.degraded_success_responses += 1
            else:
                c.successes += 1
        elif observation.status == 429:
            if observation.origin_429 == "caller":
                c.caller_4xx += 1
            else:
                c.server_failures += 1
        elif 400 <= observation.status <= 499:
            c.caller_4xx += 1
        else:
            c.server_failures += 1
    return counts


def render_markdown(counts: dict[str, Counts], *, stage: str, week_start: date) -> str:
    week_end = week_start + timedelta(days=7)
    lines = [
        "# Saayam endpoint availability — review report",
        "",
        f"Period: {week_start.isoformat()} 00:00 UTC to "
        f"{week_end.isoformat()} 00:00 UTC (exclusive); stage: `{stage}`.",
        "",
        "**Not a verified production availability figure.** Source-export "
        "completeness, API routing/status mapping, and error policy "
        "require DevSecOps review.",
        "",
        "| Endpoint | Observed | Success (2xx) | Server failures | "
        "Excluded caller 4xx | Eligible | Availability |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for endpoint in ENDPOINTS:
        c = counts[endpoint]
        percent = "N/A" if c.availability_percent is None else f"{c.availability_percent:.2f}%"
        lines.append(
            f"| `{endpoint}` | {c.observed} | {c.successes} | {c.server_failures} "
            f"| {c.caller_4xx} | {c.eligible} | {percent} |"
        )
    lines += [
        "",
        "Policy: 429 counted as a server failure only when explicitly classified "
        "`origin_429=server`; ambiguous 429s and 1xx/3xx are rejected. "
        "Known degraded 2xx count as server failures; detecting unmarked "
        "degraded 2xx still requires application evidence.",
        "",
        "A single failed request is counted once. Lambda Errors must not be "
        "added to HTTP 5xx counts unless they represent distinct requests.",
    ]
    return "\n".join(lines) + "\n"


def ensure_distinct_output(destination: Path, *inputs: Path) -> None:
    """Reject output paths that alias an input, including symlinks and hard links.

    This local preflight check assumes paths are not concurrently replaced.
    """
    for source in inputs:
        if destination.resolve() == source.resolve() or (
            destination.exists() and source.exists() and destination.samefile(source)
        ):
            raise ObservationError("output must not overwrite an input file")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Sanitized normalized JSONL")
    parser.add_argument("--stage", required=True, help="Exactly one deployed API stage")
    parser.add_argument("--week-start", required=True, help="Monday in YYYY-MM-DD (UTC)")
    parser.add_argument("--output", type=Path, help="Markdown output path (default: stdout)")
    args = parser.parse_args(argv)
    try:
        if args.output:
            ensure_distinct_output(args.output, args.input)
        week_start = date.fromisoformat(args.week_start)
        counts = summarize(read_jsonl(args.input), stage=args.stage, week_start=week_start)
        report = render_markdown(counts, stage=args.stage, week_start=week_start)
        if args.output:
            args.output.write_text(report, encoding="utf-8")
    except (ObservationError, ValueError, OSError) as exc:
        parser.exit(2, f"report failed: {exc}\n")
    if not args.output:
        print(report, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
