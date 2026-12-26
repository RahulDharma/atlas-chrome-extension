from app.db.database import Database
from app.providers.base import AtlasError
from app.schemas.evaluation import EligibleModel, RejectedModel, RejectionReason
from app.schemas.ranking import (
    ModelRankingRequest,
    ModelRankingResponse,
    ObjectiveScores,
    RankedModel,
)
from app.services.constraint_evaluator import ConstraintEvaluator


def _min_max_minimize(values: list[float]) -> list[float]:
    """Normalize metrics where lower values are better (cost, latency) to [0, 100]."""
    min_val = min(values)
    max_val = max(values)
    if max_val == min_val:
        return [100.0 for _ in values]
    span = max_val - min_val
    return [round(((max_val - v) / span) * 100.0, 6) for v in values]


def _min_max_maximize(values: list[float]) -> list[float]:
    """Normalize metrics where higher values are better (quality) to [0, 100]."""
    min_val = min(values)
    max_val = max(values)
    if max_val == min_val:
        return [100.0 for _ in values]
    span = max_val - min_val
    return [round(((v - min_val) / span) * 100.0, 6) for v in values]


class ModelRanker:
    """Ranks FEASIBLE models using contract soft-preference weights without overriding hard constraints."""

    def __init__(
        self,
        db: Database,
        evaluator: ConstraintEvaluator | None = None,
    ) -> None:
        self._db = db
        self._evaluator = evaluator or ConstraintEvaluator(db)

    async def rank(self, request: ModelRankingRequest) -> ModelRankingResponse:
        evaluation = await self._evaluator.evaluate(request)
        contract = await self._db.get_contract(request.contract_id)
        if contract is None:
            raise AtlasError(
                message=f'Contract "{request.contract_id}" not found',
                status_code=404,
                code="CONTRACT_NOT_FOUND",
            )

        rejected_models = list(evaluation.rejected_models)
        if evaluation.status == "INFEASIBLE" or not evaluation.eligible_models:
            return ModelRankingResponse(
                success=True,
                contract_id=evaluation.contract_id,
                contract_name=evaluation.contract_name,
                contract_version=evaluation.contract_version,
                task_category=evaluation.task_category,
                status="INFEASIBLE",
                ranked_models=[],
                rejected_models=rejected_models,
                total_models_evaluated=evaluation.total_models_evaluated,
            )

        soft = contract["soft_preferences"]
        cost_weight = float(soft["cost_weight"])
        latency_weight = float(soft["latency_weight"])
        quality_weight = float(soft["quality_weight"])

        rankable: list[EligibleModel] = []
        for candidate in evaluation.eligible_models:
            exclusion_reasons: list[RejectionReason] = []
            if cost_weight > 0.0 and candidate.estimated_cost is None:
                exclusion_reasons.append(
                    RejectionReason(
                        code="MISSING_RANKING_METRIC",
                        description="Estimated cost is unavailable for positive cost_weight.",
                        actual_value=None,
                        required_value="estimated_cost",
                    )
                )
            if latency_weight > 0.0 and candidate.estimated_latency_ms is None:
                exclusion_reasons.append(
                    RejectionReason(
                        code="MISSING_RANKING_METRIC",
                        description="Estimated latency is unavailable for positive latency_weight.",
                        actual_value=None,
                        required_value="estimated_latency_ms",
                    )
                )
            if quality_weight > 0.0 and candidate.estimated_quality_score is None:
                exclusion_reasons.append(
                    RejectionReason(
                        code="MISSING_RANKING_METRIC",
                        description="Estimated quality score is unavailable for positive quality_weight.",
                        actual_value=None,
                        required_value="estimated_quality_score",
                    )
                )

            if exclusion_reasons:
                rejected_models.append(
                    RejectedModel(
                        model_id=candidate.model_id,
                        provider=candidate.provider,
                        model_name=candidate.model_name,
                        rejection_reasons=exclusion_reasons,
                    )
                )
            else:
                rankable.append(candidate)

        if not rankable:
            return ModelRankingResponse(
                success=True,
                contract_id=evaluation.contract_id,
                contract_name=evaluation.contract_name,
                contract_version=evaluation.contract_version,
                task_category=evaluation.task_category,
                status="INFEASIBLE",
                ranked_models=[],
                rejected_models=rejected_models,
                total_models_evaluated=evaluation.total_models_evaluated,
            )

        cost_scores = _min_max_minimize([float(c.estimated_cost) for c in rankable])
        latency_scores = (
            _min_max_minimize([float(c.estimated_latency_ms) for c in rankable])
            if all(c.estimated_latency_ms is not None for c in rankable)
            else [0.0 for _ in rankable]
        )
        quality_scores = (
            _min_max_maximize([float(c.estimated_quality_score) for c in rankable])
            if all(c.estimated_quality_score is not None for c in rankable)
            else [0.0 for _ in rankable]
        )

        scored: list[RankedModel] = []
        for idx, candidate in enumerate(rankable):
            c_score = cost_scores[idx]
            l_score = latency_scores[idx]
            q_score = quality_scores[idx]
            total_score = round(
                (c_score * cost_weight)
                + (l_score * latency_weight)
                + (q_score * quality_weight),
                6,
            )
            scored.append(
                RankedModel(
                    rank=0,
                    model_id=candidate.model_id,
                    provider=candidate.provider,
                    model_name=candidate.model_name,
                    total_score=total_score,
                    objective_scores=ObjectiveScores(
                        cost_score=c_score,
                        latency_score=l_score,
                        quality_score=q_score,
                    ),
                    estimated_cost=candidate.estimated_cost,
                    estimated_latency_ms=candidate.estimated_latency_ms,
                    estimated_quality_score=candidate.estimated_quality_score,
                )
            )

        scored.sort(
            key=lambda m: (
                -m.total_score,
                -(m.estimated_quality_score if m.estimated_quality_score is not None else 0.0),
                m.estimated_cost,
                m.estimated_latency_ms if m.estimated_latency_ms is not None else float("inf"),
                m.model_id,
            )
        )

        ranked_models = [
            item.model_copy(update={"rank": rank_idx})
            for rank_idx, item in enumerate(scored, start=1)
        ]

        return ModelRankingResponse(
            success=True,
            contract_id=evaluation.contract_id,
            contract_name=evaluation.contract_name,
            contract_version=evaluation.contract_version,
            task_category=evaluation.task_category,
            status="FEASIBLE",
            ranked_models=ranked_models,
            rejected_models=rejected_models,
            total_models_evaluated=evaluation.total_models_evaluated,
        )
