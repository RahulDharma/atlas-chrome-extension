from dataclasses import dataclass

from app.db.database import Database
from app.schemas.feedback import QualityEvaluationInput


@dataclass(frozen=True)
class ValidObservation:
    execution_id: str
    model_id: str
    task_category: str
    succeeded: bool
    actual_latency_ms: float | None
    actual_input_tokens: int | None
    actual_output_tokens: int | None
    actual_cost: float | None
    quality_score: float | None


@dataclass(frozen=True)
class SkippedObservation:
    execution_id: str
    model_id: str | None
    task_category: str
    reason: str


@dataclass(frozen=True)
class CollectedFeedbackBatch:
    total_examined: int
    valid_observations: list[ValidObservation]
    skipped_observations: list[SkippedObservation]


class FeedbackCollector:
    """Collects genuine, unprocessed execution observations from execution_logs."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def collect(
        self,
        quality_evaluations: list[QualityEvaluationInput] | None = None,
    ) -> CollectedFeedbackBatch:
        quality_by_exec: dict[str, float] = {
            item.execution_id: float(item.quality_score)
            for item in (quality_evaluations or [])
        }

        raw_logs = await self._db.list_unprocessed_execution_logs()
        valid: list[ValidObservation] = []
        skipped: list[SkippedObservation] = []

        model_cache: dict[str, dict | None] = {}

        for log in raw_logs:
            exec_id = str(log["id"])
            model_id = log.get("selected_model_id")
            task_category = str(log.get("task_category") or "").strip().lower()
            status = str(log.get("status") or "").strip().upper()

            if not model_id or status not in ("SUCCEEDED", "FAILED"):
                skipped.append(
                    SkippedObservation(
                        execution_id=exec_id,
                        model_id=model_id,
                        task_category=task_category or "unknown",
                        reason="INCOMPLETE_OR_INFEASIBLE_LOG",
                    )
                )
                continue

            if not task_category:
                skipped.append(
                    SkippedObservation(
                        execution_id=exec_id,
                        model_id=model_id,
                        task_category="unknown",
                        reason="MISSING_TASK_CATEGORY",
                    )
                )
                continue

            if model_id not in model_cache:
                model_cache[model_id] = await self._db.get_model(model_id)
            model = model_cache[model_id]

            if model is None:
                skipped.append(
                    SkippedObservation(
                        execution_id=exec_id,
                        model_id=model_id,
                        task_category=task_category,
                        reason="MODEL_NOT_FOUND",
                    )
                )
                continue

            if not model.get("is_active", False):
                skipped.append(
                    SkippedObservation(
                        execution_id=exec_id,
                        model_id=model_id,
                        task_category=task_category,
                        reason="INACTIVE_MODEL",
                    )
                )
                continue

            raw_latency = log.get("actual_latency_ms")
            actual_latency = (
                float(raw_latency)
                if raw_latency is not None and float(raw_latency) > 0.0
                else None
            )

            valid.append(
                ValidObservation(
                    execution_id=exec_id,
                    model_id=model_id,
                    task_category=task_category,
                    succeeded=(status == "SUCCEEDED"),
                    actual_latency_ms=actual_latency if status == "SUCCEEDED" else None,
                    actual_input_tokens=log.get("actual_input_tokens"),
                    actual_output_tokens=log.get("actual_output_tokens"),
                    actual_cost=log.get("actual_cost") if status == "SUCCEEDED" else None,
                    quality_score=quality_by_exec.get(exec_id),
                )
            )

        return CollectedFeedbackBatch(
            total_examined=len(raw_logs),
            valid_observations=valid,
            skipped_observations=skipped,
        )
