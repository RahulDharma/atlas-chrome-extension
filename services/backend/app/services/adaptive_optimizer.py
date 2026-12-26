from datetime import datetime, timezone
from uuid import uuid4

from app.db.database import Database
from app.schemas.feedback import (
    FeedbackModelCategoryItem,
    FeedbackModelResponse,
    FeedbackProcessRequest,
    FeedbackProcessResponse,
    FeedbackSummaryResponse,
)
from app.providers.base import AtlasError
from app.services.feedback_collector import FeedbackCollector

OUTLIER_DAMPING_MIN_OBS = 5
OUTLIER_LATENCY_MULTIPLIER = 5.0


def compute_ema(
    previous_estimate: float | None,
    new_observation: float,
    alpha: float,
) -> float:
    """Exponential Moving Average: new_estimate = alpha * new_observation + (1 - alpha) * previous_estimate."""
    if previous_estimate is None:
        return round(new_observation, 6)
    return round((alpha * new_observation) + ((1.0 - alpha) * previous_estimate), 6)


def _clamp_latency_outlier(
    previous_estimate: float | None,
    new_observation: float,
    observation_count: int,
) -> float:
    if (
        previous_estimate is not None
        and previous_estimate > 0.0
        and observation_count >= OUTLIER_DAMPING_MIN_OBS
    ):
        ceiling = previous_estimate * OUTLIER_LATENCY_MULTIPLIER
        if new_observation > ceiling:
            return ceiling
    return new_observation


class AdaptiveOptimizer:
    """Applies transactional, idempotent EMA updates to model_performance from execution_logs."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._collector = FeedbackCollector(db)

    async def process_feedback(
        self,
        request: FeedbackProcessRequest,
    ) -> FeedbackProcessResponse:
        conn = self._db._require_conn()
        alpha = float(request.alpha)

        async with self._db._feedback_lock:
            batch = await self._collector.collect(request.quality_evaluations)
            now = datetime.now(timezone.utc).isoformat()
            run_id = f"fbr_{uuid4().hex[:12]}"

            updated_models: set[str] = set()
            updated_categories: set[tuple[str, str]] = set()

            await conn.execute("BEGIN IMMEDIATE;")
            try:
                for obs in batch.valid_observations:
                    cursor = await conn.execute(
                        """
                        SELECT
                            estimated_latency_ms,
                            estimated_quality_score,
                            availability_rate,
                            observation_count
                        FROM model_performance
                        WHERE model_id = ? AND task_category = ?;
                        """,
                        (obs.model_id, obs.task_category),
                    )
                    existing = await cursor.fetchone()

                    prev_latency = (
                        float(existing["estimated_latency_ms"])
                        if existing is not None and existing["estimated_latency_ms"] is not None
                        else None
                    )
                    prev_quality = (
                        float(existing["estimated_quality_score"])
                        if existing is not None and existing["estimated_quality_score"] is not None
                        else None
                    )
                    prev_availability = (
                        float(existing["availability_rate"])
                        if existing is not None and existing["availability_rate"] is not None
                        else None
                    )
                    prev_count = int(existing["observation_count"]) if existing is not None else 0

                    # A. Latency EMA (successful executions with valid actual latency only)
                    new_latency = prev_latency
                    if obs.succeeded and obs.actual_latency_ms is not None:
                        damped_latency = _clamp_latency_outlier(
                            prev_latency,
                            obs.actual_latency_ms,
                            prev_count,
                        )
                        new_latency = compute_ema(prev_latency, damped_latency, alpha)

                    # B. Availability EMA (1.0 for SUCCEEDED, 0.0 for FAILED)
                    availability_outcome = 1.0 if obs.succeeded else 0.0
                    new_availability = compute_ema(prev_availability, availability_outcome, alpha)

                    # C. Quality EMA (only updated when explicit validated evaluation is provided)
                    new_quality = prev_quality
                    if obs.quality_score is not None:
                        new_quality = compute_ema(prev_quality, obs.quality_score, alpha)

                    new_count = prev_count + 1
                    perf_id = f"prf_{uuid4().hex[:12]}"

                    await conn.execute(
                        """
                        INSERT INTO model_performance (
                            id,
                            model_id,
                            task_category,
                            estimated_latency_ms,
                            estimated_quality_score,
                            availability_rate,
                            observation_count,
                            last_updated
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(model_id, task_category) DO UPDATE SET
                            estimated_latency_ms = excluded.estimated_latency_ms,
                            estimated_quality_score = excluded.estimated_quality_score,
                            availability_rate = excluded.availability_rate,
                            observation_count = excluded.observation_count,
                            last_updated = excluded.last_updated;
                        """,
                        (
                            perf_id,
                            obs.model_id,
                            obs.task_category,
                            new_latency,
                            new_quality,
                            new_availability,
                            new_count,
                            now,
                        ),
                    )

                    await conn.execute(
                        """
                        INSERT INTO feedback_processed_logs (
                            execution_id,
                            model_id,
                            task_category,
                            outcome,
                            skip_reason,
                            processed_at
                        )
                        VALUES (?, ?, ?, 'PROCESSED', NULL, ?);
                        """,
                        (obs.execution_id, obs.model_id, obs.task_category, now),
                    )

                    updated_models.add(obs.model_id)
                    updated_categories.add((obs.model_id, obs.task_category))

                for skipped in batch.skipped_observations:
                    await conn.execute(
                        """
                        INSERT INTO feedback_processed_logs (
                            execution_id,
                            model_id,
                            task_category,
                            outcome,
                            skip_reason,
                            processed_at
                        )
                        VALUES (?, ?, ?, 'SKIPPED', ?, ?);
                        """,
                        (
                            skipped.execution_id,
                            skipped.model_id,
                            skipped.task_category,
                            skipped.reason,
                            now,
                        ),
                    )

                await conn.execute(
                    """
                    INSERT INTO feedback_runs (
                        id,
                        alpha,
                        total_logs_examined,
                        valid_observations_processed,
                        observations_skipped,
                        models_updated,
                        task_categories_updated,
                        processed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        run_id,
                        alpha,
                        batch.total_examined,
                        len(batch.valid_observations),
                        len(batch.skipped_observations),
                        len(updated_models),
                        len(updated_categories),
                        now,
                    ),
                )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

        return FeedbackProcessResponse(
            success=True,
            run_id=run_id,
            alpha=alpha,
            total_logs_examined=batch.total_examined,
            valid_observations_processed=len(batch.valid_observations),
            observations_skipped=len(batch.skipped_observations),
            models_updated=len(updated_models),
            task_categories_updated=len(updated_categories),
            processed_at=now,
        )

    async def get_summary(self) -> FeedbackSummaryResponse:
        summary = await self._db.get_feedback_summary()
        return FeedbackSummaryResponse(success=True, **summary)

    async def get_model_feedback(self, model_id: str) -> FeedbackModelResponse:
        model = await self._db.get_model(model_id)
        if model is None:
            raise AtlasError(
                message=f'Model "{model_id}" not found',
                status_code=404,
                code="MODEL_NOT_FOUND",
            )

        rows = await self._db.list_model_performance(model_id)
        categories = [
            FeedbackModelCategoryItem(
                task_category=row["task_category"],
                estimated_latency_ms=row["estimated_latency_ms"],
                availability_rate=row["availability_rate"],
                estimated_quality_score=row["estimated_quality_score"],
                observation_count=row["observation_count"],
                last_updated=row["last_updated"],
            )
            for row in rows
        ]
        return FeedbackModelResponse(
            success=True,
            model_id=model["id"],
            provider=model["provider"],
            model_name=model["model_name"],
            is_active=model["is_active"],
            categories=categories,
        )
