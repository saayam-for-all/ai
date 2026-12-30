import json
from utils.client import get_gemini_client, get_groq_client
from utils.model_fallback import (
    ModelChainBusy,
    ModelChainExhausted,
    ModelNotConfiguredError,
    ModelResponseError,
    ModelTarget,
    estimate_prompt_tokens,
    run_model_chain,
)
from utils.predict_category_list import (
    help_categories,
    TAXONOMY,
    category_name_to_number,
    get_top_level_categories,
    get_direct_children,
    get_category_hierarchy,
)
from utils.routing_for_categories import is_elderly_context
from utils import token_usage
from config.all_prompts import (
    SINGLE_CLASSIFICATION_INSTRUCTIONS,
    RANKED_CLASSIFICATION_INSTRUCTIONS,
    CLASSIFICATION_ROUTING_HINT,
    SINGLE_CLASSIFICATION_OUTPUT,
    RANKED_CLASSIFICATION_OUTPUT,
)

# Minimum confidence for a lower-ranked specific category to beat a General top pick.
# A specific category ranked first is accepted regardless of this threshold.
MIN_SPECIFIC_CONFIDENCE = 0.9


class GroqClassificationService:
    def __init__(self, temperature=0.8, top_p=0.3):
        self.temperature = temperature
        self.top_p = top_p

    @staticmethod
    def _groq_extra_kwargs(target: ModelTarget) -> dict:
        """Return only the request options configured for this model."""
        if target.reasoning_effort:
            return {"reasoning_effort": target.reasoning_effort}
        return {}

    @staticmethod
    def _gardening_routing_hint(candidates: list[str]) -> str | None:
        """Guide gardening requests toward the Garden category."""
        garden_id = category_name_to_number.get("GARDEN")
        if not garden_id:
            return None

        ancestors = [
            category_id
            for category_id in candidates
            if garden_id == category_id
            or garden_id.startswith(f"{category_id}.")
        ]
        # Only hint when the Garden path is actually selectable at this level.
        if not ancestors:
            return None

        garden_name = help_categories.get(garden_id, "GARDEN")
        target_id = max(ancestors, key=len)
        target_name = help_categories.get(target_id, target_id)

        return (
            "Gardening routing rule: For gardening, garden maintenance, "
            "landscaping, lawn care, or outdoor upkeep, prefer the Garden path. "
            f"Garden category: {garden_id} ({garden_name}). "
            f"Current applicable path: {target_id} ({target_name}). "
            "Do not choose GENERAL_CATEGORY for a clear gardening request."
        )

    def _build_prompt_for_candidates(
        self, description: str, candidates: list[str]
    ) -> str:
        candidate_lines = []
        for category_id in candidates:
            category_name = help_categories.get(category_id, "")
            category_description = TAXONOMY.get(category_name, "")
            if category_description:
                candidate_lines.append(
                    f"{category_id}: {category_name} - {category_description}"
                )
            else:
                candidate_lines.append(f"{category_id}: {category_name}")
        candidates_text = "\n".join(candidate_lines)

        prompt_lines = list(SINGLE_CLASSIFICATION_INSTRUCTIONS)
        gardening_hint = self._gardening_routing_hint(candidates)
        if gardening_hint:
            prompt_lines.append(gardening_hint)

        if set(candidates) == set(get_top_level_categories()):
            prompt_lines.extend(CLASSIFICATION_ROUTING_HINT)

        prompt_lines.extend(
            [
                f"Categories:\n{candidates_text}",
                f"Description: {description}",
                *SINGLE_CLASSIFICATION_OUTPUT,
            ]
        )

        return "\n".join(prompt_lines)

    def _build_ranked_prompt_for_candidates(
        self, description: str, candidates: list[str]
    ) -> str:
        candidate_lines = []
        for category_id in candidates:
            category_name = help_categories.get(category_id, "")
            category_description = TAXONOMY.get(category_name, "")
            if category_description:
                candidate_lines.append(
                    f"{category_id}: {category_name} - {category_description}"
                )
            else:
                candidate_lines.append(f"{category_id}: {category_name}")
        candidates_text = "\n".join(candidate_lines)

        prompt_lines = list(RANKED_CLASSIFICATION_INSTRUCTIONS)
        gardening_hint = self._gardening_routing_hint(candidates)
        if gardening_hint:
            prompt_lines.append(gardening_hint)
        if set(candidates) == set(get_top_level_categories()):
            prompt_lines.extend(CLASSIFICATION_ROUTING_HINT)

        prompt_lines.extend(
            [
                f"Categories:\n{candidates_text}",
                f"Description: {description}",
                *RANKED_CLASSIFICATION_OUTPUT,
            ]
        )

        return "\n".join(prompt_lines)

    def _normalize_confidence(self, value) -> float:
        try:
            confidence = float(value)
        except (TypeError, ValueError):
            return 0.0
        if confidence < 0.0:
            return 0.0
        if confidence > 1.0:
            return 1.0
        return confidence

    def _normalize_category_id(
        self, category_id: str | None, candidate_set: set[str]
    ) -> str | None:
        if not category_id:
            return None
        if category_id in candidate_set:
            return category_id
        mapped = category_name_to_number.get(category_id)
        if mapped and mapped in candidate_set:
            return mapped
        return None

    def _request_json(
        self,
        target: ModelTarget,
        prompt: str,
        accumulator: dict,
        depth: int,
    ) -> dict:
        """Call one configured model and decode its classification JSON."""
        if target.provider == "groq":
            client = get_groq_client()
            if client is None:
                raise ModelNotConfiguredError("Groq client not initialized")

            response = client.chat.completions.create(
                model=target.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.temperature,
                top_p=self.top_p,
                response_format={"type": "json_object"},
                **self._groq_extra_kwargs(target),
            )
            token_usage.record(
                accumulator,
                response,
                provider=target.provider,
                model=target.model,
                depth=depth,
            )
            content = response.choices[0].message.content
        elif target.provider == "gemini":
            gemini_client = get_gemini_client()
            if gemini_client is None:
                raise ModelNotConfiguredError("Gemini client not initialized")

            response = gemini_client.models.generate_content(
                model=target.model,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            token_usage.record(
                accumulator,
                response,
                provider=target.provider,
                model=target.model,
                depth=depth,
            )
            content = response.text
        else:
            raise ModelResponseError(f"Unsupported model provider: {target.provider}")

        if not content or not str(content).strip():
            raise ModelResponseError(f"{target.provider} response content is empty")

        decoded = json.loads(str(content).strip())
        if not isinstance(decoded, dict):
            raise ModelResponseError(f"{target.provider} response must be a JSON object")
        return decoded

    def _predict_single_target(
        self,
        target: ModelTarget,
        prompt: str,
        candidates: set[str],
        accumulator: dict,
        depth: int,
    ) -> dict | None:
        data = self._request_json(target, prompt, accumulator, depth)
        category_id = data.get("category")
        normalized_id = self._normalize_category_id(category_id, candidates)
        if not normalized_id:
            return None
        return {
            "category": normalized_id,
            "confidence": self._normalize_confidence(data.get("confidence")),
        }

    def _predict_ranked_target(
        self,
        target: ModelTarget,
        prompt: str,
        candidates: set[str],
        accumulator: dict,
        depth: int,
    ) -> list[dict]:
        data = self._request_json(target, prompt, accumulator, depth)
        return self._parse_ranked_categories(data, candidates)

    def _parse_ranked_categories(
        self, response_data: dict, candidate_set: set[str]
    ) -> list[dict]:
        categories = response_data.get("categories")
        if not categories and "category" in response_data:
            categories = [
                {
                    "category": response_data.get("category"),
                    "confidence": response_data.get("confidence", 0.0),
                }
            ]

        if not isinstance(categories, list):
            return []

        ranked_results = []
        for item in categories:
            if isinstance(item, dict):
                category_id = item.get("category")
                confidence = self._normalize_confidence(item.get("confidence"))
            elif isinstance(item, str):
                category_id = item
                confidence = 0.0
            else:
                continue

            normalized_id = self._normalize_category_id(category_id, candidate_set)
            if normalized_id:
                ranked_results.append(
                    {"category": normalized_id, "confidence": confidence}
                )

        return ranked_results

    def _predict_one_level(
        self,
        description: str,
        candidates: list[str],
        accumulator: dict,
        depth: int,
        *,
        skip_targets: set[tuple[str, str]] | None = None,
        deadline_monotonic: float | None = None,
    ) -> dict | None:
        if not candidates:
            return None

        prompt = self._build_prompt_for_candidates(description, candidates)
        candidate_set = set(candidates)
        return run_model_chain(
            invoke=lambda target: self._predict_single_target(
                target,
                prompt,
                candidate_set,
                accumulator,
                depth,
            ),
            is_valid=bool,
            operation=f"predict_category.single.depth_{depth}",
            skip_targets=skip_targets,
            deadline_monotonic=deadline_monotonic,
            estimated_tokens=estimate_prompt_tokens(prompt),
        )

    def _predict_ranked_level(
        self,
        description: str,
        candidates: list[str],
        accumulator: dict,
        depth: int,
        *,
        skip_targets: set[tuple[str, str]] | None = None,
        deadline_monotonic: float | None = None,
    ) -> list[dict]:
        if not candidates:
            return []

        prompt = self._build_ranked_prompt_for_candidates(description, candidates)
        candidate_set = set(candidates)
        return run_model_chain(
            invoke=lambda target: self._predict_ranked_target(
                target,
                prompt,
                candidate_set,
                accumulator,
                depth,
            ),
            is_valid=bool,
            operation=f"predict_category.ranked.depth_{depth}",
            skip_targets=skip_targets,
            deadline_monotonic=deadline_monotonic,
            estimated_tokens=estimate_prompt_tokens(prompt),
        )

    def predict_categories(
        self,
        description: str,
        *,
        deadline_monotonic: float | None = None,
    ) -> tuple:
        """Walk the taxonomy, returning (ranked results, usage).

        The accumulator is built and logged here rather than inside the walk,
        which has four exit points. Classification is the one service whose
        usage is also returned to the caller - `body.token_usage` predates this
        module - so it both logs and returns.

        ``deadline_monotonic`` is an absolute ``time.monotonic()`` cutoff from
        the Lambda remaining-time budget (#283). Models that time out are
        skipped for later levels in the same request.
        """
        usage_accumulator = token_usage.new_accumulator()
        skip_targets: set[tuple[str, str]] = set()
        try:
            return self._walk_taxonomy(
                description,
                usage_accumulator,
                skip_targets=skip_targets,
                deadline_monotonic=deadline_monotonic,
            )
        finally:
            token_usage.log_usage(
                "predict_category",
                usage_accumulator,
                description_chars=len(description or ""),
            )

    @staticmethod
    def _format_leaf_results(ranked_level: list[dict]) -> list[dict]:
        """Return unique specific categories, using General only as a fallback."""
        top_level_ids = set(get_top_level_categories())
        seen: set[str] = set()
        results = []
        general_result = None

        for item in ranked_level:
            category_id = item.get("category")
            if not category_id:
                continue

            if category_id == category_name_to_number.get("GENERAL_CATEGORY"):
                if general_result is None:
                    general_id = category_name_to_number.get("GENERAL_CATEGORY")
                    general_name = help_categories.get(general_id)
                    if general_name:
                        general_result = {
                            "category_number": general_id,
                            "category_name": general_name,
                            "confidence": item.get("confidence", 0.0),
                            "hierarchy": get_category_hierarchy(general_id),
                        }
                continue

            # Never expose top-level parent categories as suggestions.
            if category_id in top_level_ids or category_id in seen:
                continue

            category_name = help_categories.get(category_id)
            if not category_name:
                continue

            seen.add(category_id)
            results.append(
                {
                    "category_number": category_id,
                    "category_name": category_name,
                    "confidence": item.get("confidence", 0.0),
                    "hierarchy": get_category_hierarchy(category_id),
                }
            )

            if len(results) == 3:
                break

        # General is permitted only when there is no specific result.
        if results:
            return results
        if general_result is not None:
            return [general_result]
        return []

    @staticmethod
    def _choose_path(ranked_level: list[dict]) -> str | None:
        """Pick the category to descend into, preferring specific over General.

        General has no children, so ranking it first ends the walk. When the
        model also offers a specific category with at least weak-match
        confidence, follow that instead so General stays a true fallback.
        """
        top_choice = ranked_level[0].get("category")
        general_id = category_name_to_number.get("GENERAL_CATEGORY")
        if top_choice != general_id:
            return top_choice

        for item in ranked_level[1:]:
            category_id = item.get("category")
            if (
                category_id
                and category_id != general_id
                and item.get("confidence", 0.0) >= MIN_SPECIFIC_CONFIDENCE
            ):
                return category_id
        return top_choice

    def _walk_taxonomy(
        self,
        description: str,
        usage_accumulator: dict,
        *,
        skip_targets: set[tuple[str, str]],
        deadline_monotonic: float | None = None,
    ) -> tuple:
        candidates = get_top_level_categories()
        depth = 0
        last_ranked: list[dict] | None = None

        if is_elderly_context(description):
            category_id = "6"
            candidates = get_direct_children(category_id)

        while candidates:
            try:
                ranked_level = self._predict_ranked_level(
                    description,
                    candidates,
                    accumulator=usage_accumulator,
                    depth=depth,
                    skip_targets=skip_targets,
                    deadline_monotonic=deadline_monotonic,
                )
            except ModelChainBusy:
                # Busy stays busy (#277). A later 429/timeout must still become
                # 503 AI_BUSY so the web client can fall back to the picker.
                raise
            except ModelChainExhausted:
                # A later level ran out of time or models. Prefer a partial
                # answer only when an earlier level produced a client-facing
                # category. Top-level parents are dropped by
                # _format_leaf_results, so an empty list is not a partial
                # answer: re-raise so the handler can still return 502.
                if last_ranked is not None:
                    partial = self._format_leaf_results(last_ranked)
                    if partial:
                        return partial, usage_accumulator
                raise

            if not ranked_level:
                return [], usage_accumulator

            top_choice = self._choose_path(ranked_level)
            if not top_choice:
                return [], usage_accumulator

            last_ranked = ranked_level
            next_candidates = get_direct_children(top_choice)
            if not next_candidates:
                return self._format_leaf_results(ranked_level), usage_accumulator

            candidates = next_candidates
            depth += 1

        return [], usage_accumulator


def predict_categories(description, *, deadline_monotonic: float | None = None):
    service = GroqClassificationService()
    return service.predict_categories(
        description, deadline_monotonic=deadline_monotonic
    )
