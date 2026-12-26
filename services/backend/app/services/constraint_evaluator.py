from typing import Any

from app.db.database import Database
from app.providers.base import AtlasError
from app.schemas.evaluation import (
    ConstraintEvaluationRequest,
    ConstraintEvaluationResponse,
    EligibleModel,
    RejectedModel,
    RejectionReason,
)


def calculate_estimated_cost(
    estimated_input_tokens: int,
    estimated_output_tokens: int,
    input_price_per_million: float,
    output_price_per_million: float,
) -> float:
    input_cost = estimated_input_tokens * input_price_per_million / 1_000_000
    output_cost = estimated_output_tokens * output_price_per_million / 1_000_000
    return round(input_cost + output_cost, 10)


class ConstraintEvaluator:
    """Evaluates registered models against a specific immutable Application Contract version."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def evaluate(
        self,
        request: ConstraintEvaluationRequest,
    ) -> ConstraintEvaluationResponse:
        contract = await self._db.get_contract(request.contract_id)
        if contract is None:
            raise AtlasError(
                message=f'Contract "{request.contract_id}" not found',
                status_code=404,
                code="CONTRACT_NOT_FOUND",
            )

        hard = contract["hard_constraints"]
        models = await self._db.list_models()

        eligible_models: list[EligibleModel] = []
        rejected_models: list[RejectedModel] = []

        for model in models:
            perf = await self._db.get_model_performance_by_category(
                model_id=model["id"],
                task_category=request.task_category,
            )
            reasons, estimated_cost, est_latency, est_quality = self._evaluate_model(
                model=model,
                perf=perf,
                hard=hard,
                input_tokens=request.estimated_input_tokens,
                output_tokens=request.estimated_output_tokens,
                task_category=request.task_category,
            )

            if reasons:
                rejected_models.append(
                    RejectedModel(
                        model_id=model["id"],
                        provider=model["provider"],
                        model_name=model["model_name"],
                        rejection_reasons=reasons,
                    )
                )
            else:
                assert estimated_cost is not None
                assert est_latency is not None
                assert est_quality is not None
                eligible_models.append(
                    EligibleModel(
                        model_id=model["id"],
                        provider=model["provider"],
                        model_name=model["model_name"],
                        estimated_cost=estimated_cost,
                        estimated_latency_ms=est_latency,
                        estimated_quality_score=est_quality,
                    )
                )

        status = "FEASIBLE" if eligible_models else "INFEASIBLE"
        return ConstraintEvaluationResponse(
            success=True,
            contract_id=contract["id"],
            contract_name=contract["contract_name"],
            contract_version=contract["version"],
            task_category=request.task_category,
            status=status,
            eligible_models=eligible_models,
            rejected_models=rejected_models,
            total_models_evaluated=len(models),
        )

    def _evaluate_model(
        self,
        *,
        model: dict[str, Any],
        perf: dict[str, Any] | None,
        hard: dict[str, Any],
        input_tokens: int,
        output_tokens: int,
        task_category: str,
    ) -> tuple[list[RejectionReason], float | None, float | None, float | None]:
        reasons: list[RejectionReason] = []

        # A. Model availability
        if not model.get("is_active", False):
            reasons.append(
                RejectionReason(
                    code="INACTIVE_MODEL",
                    description="Model is currently inactive in the Model Registry.",
                    actual_value=False,
                    required_value=True,
                )
            )

        # B. Allowed providers (empty list means no provider restriction)
        allowed_providers: list[str] = hard.get("allowed_providers", [])
        if allowed_providers:
            allowed_set = {p.strip().lower() for p in allowed_providers}
            model_provider = str(model.get("provider", "")).strip().lower()
            if model_provider not in allowed_set:
                reasons.append(
                    RejectionReason(
                        code="DISALLOWED_PROVIDER",
                        description="Model provider is not in the contract's allowed_providers list.",
                        actual_value=model.get("provider"),
                        required_value=allowed_providers,
                    )
                )

        # C. Maximum estimated cost
        max_cost = float(hard["max_cost_per_request"])
        in_price = model.get("input_price_per_million_tokens")
        out_price = model.get("output_price_per_million_tokens")
        estimated_cost: float | None = None
        if in_price is None or out_price is None:
            reasons.append(
                RejectionReason(
                    code="COST_ESTIMATE_UNAVAILABLE",
                    description="Model pricing information is unavailable to verify maximum cost.",
                    actual_value=None,
                    required_value=max_cost,
                )
            )
        else:
            estimated_cost = calculate_estimated_cost(
                estimated_input_tokens=input_tokens,
                estimated_output_tokens=output_tokens,
                input_price_per_million=float(in_price),
                output_price_per_million=float(out_price),
            )
            if estimated_cost > max_cost:
                reasons.append(
                    RejectionReason(
                        code="MAX_COST_EXCEEDED",
                        description="Estimated request cost exceeds contract max_cost_per_request.",
                        actual_value=estimated_cost,
                        required_value=max_cost,
                    )
                )

        # D. Maximum latency
        max_latency = float(hard["max_latency_ms"])
        est_latency_raw = perf.get("estimated_latency_ms") if perf else None
        est_latency: float | None = float(est_latency_raw) if est_latency_raw is not None else None
        if est_latency is None:
            reasons.append(
                RejectionReason(
                    code="LATENCY_ESTIMATE_UNAVAILABLE",
                    description=(
                        f'Estimated latency for task category "{task_category}" is unavailable.'
                    ),
                    actual_value=None,
                    required_value=max_latency,
                )
            )
        elif est_latency > max_latency:
            reasons.append(
                RejectionReason(
                    code="MAX_LATENCY_EXCEEDED",
                    description="Estimated model latency exceeds contract max_latency_ms.",
                    actual_value=est_latency,
                    required_value=max_latency,
                )
            )

        # E. Minimum quality
        min_quality = float(hard["min_quality_score"])
        est_quality_raw = perf.get("estimated_quality_score") if perf else None
        est_quality: float | None = float(est_quality_raw) if est_quality_raw is not None else None
        if est_quality is None:
            reasons.append(
                RejectionReason(
                    code="QUALITY_ESTIMATE_UNAVAILABLE",
                    description=(
                        f'Estimated quality score for task category "{task_category}" is unavailable.'
                    ),
                    actual_value=None,
                    required_value=min_quality,
                )
            )
        elif est_quality < min_quality:
            reasons.append(
                RejectionReason(
                    code="MIN_QUALITY_NOT_MET",
                    description="Estimated model quality score is below contract min_quality_score.",
                    actual_value=est_quality,
                    required_value=min_quality,
                )
            )

        # F. Required capabilities
        required_caps: list[str] = hard.get("required_capabilities", [])
        supported_caps: list[str] = model.get("supported_capabilities", [])
        supported_set = {c.strip().lower() for c in supported_caps}
        for req_cap in required_caps:
            if req_cap.strip().lower() not in supported_set:
                reasons.append(
                    RejectionReason(
                        code="MISSING_REQUIRED_CAPABILITY",
                        description=f'Model lacks required capability "{req_cap}".',
                        actual_value=supported_caps,
                        required_value=req_cap,
                    )
                )

        # G. Privacy requirements (never assume without explicit metadata)
        privacy_reqs: list[str] = hard.get("privacy_requirements", [])
        privacy_attrs = model.get("privacy_attributes")
        if privacy_reqs:
            attr_set = (
                {str(p).strip().lower() for p in privacy_attrs}
                if isinstance(privacy_attrs, list)
                else set()
            )
            for req_privacy in privacy_reqs:
                if req_privacy.strip().lower() not in attr_set:
                    reasons.append(
                        RejectionReason(
                            code="UNKNOWN_PRIVACY_ATTRIBUTE",
                            description=(
                                f'Model has no verified privacy attribute for "{req_privacy}".'
                            ),
                            actual_value=privacy_attrs,
                            required_value=req_privacy,
                        )
                    )

        return reasons, estimated_cost, est_latency, est_quality
