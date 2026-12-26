import time

from app.db.database import Database
from app.providers.base import AtlasError, GenerateTextInput
from app.providers.registry import ProviderRegistry
from app.schemas.ranking import ModelRankingRequest
from app.schemas.routing import (
    ExecutionMetrics,
    FallbackAttempt,
    RoutingExecuteRequest,
    RoutingExecuteResponse,
    SelectedModelSummary,
)
from app.services.constraint_evaluator import calculate_estimated_cost
from app.services.model_ranker import ModelRanker

_PROVIDER_ID_MAP: dict[str, str] = {
    "google": "gemini",
    "gemini": "gemini",
    "nvidia": "nvidia",
    "openrouter": "openrouter",
    "groq": "groq",
}

_NON_RETRYABLE_CODES: frozenset[str] = frozenset(
    {
        "VALIDATION_ERROR",
        "UNSUPPORTED_OPERATION",
        "PROVIDER_AUTH_ERROR",
        "PROVIDER_INVALID_MODEL",
        "MODEL_NOT_CONFIGURED",
        "PROVIDER_NOT_FOUND",
    }
)


def estimate_input_tokens(prompt: str) -> int:
    return max(1, (len(prompt) + 3) // 4)


def resolve_adapter_id(registry_provider: str) -> str:
    return _PROVIDER_ID_MAP.get(registry_provider.strip().lower(), registry_provider.strip().lower())


class RoutingService:
    """Orchestrates Contract -> Evaluation -> Ranking -> Execution -> Logging."""

    def __init__(
        self,
        db: Database,
        registry: ProviderRegistry,
        ranker: ModelRanker | None = None,
    ) -> None:
        self._db = db
        self._registry = registry
        self._ranker = ranker or ModelRanker(db)

    async def execute(self, request: RoutingExecuteRequest) -> RoutingExecuteResponse:
        est_in = request.estimated_input_tokens or estimate_input_tokens(request.prompt)
        est_out = request.estimated_output_tokens or 256

        # A-D: Load contract, evaluate hard constraints, and rank FEASIBLE models
        ranking = await self._ranker.rank(
            ModelRankingRequest(
                contract_id=request.contract_id,
                task_category=request.task_category,
                estimated_input_tokens=est_in,
                estimated_output_tokens=est_out,
            )
        )

        contract = await self._db.get_contract(request.contract_id)
        assert contract is not None
        allow_fallback = bool(contract["hard_constraints"].get("allow_fallback", False))

        # C: Explicit INFEASIBLE response without executing any provider
        if ranking.status == "INFEASIBLE" or not ranking.ranked_models:
            exec_log = await self._db.record_execution_log(
                contract_id=ranking.contract_id,
                contract_version=ranking.contract_version,
                selected_model_id=None,
                provider=None,
                provider_model_id=None,
                task_category=ranking.task_category,
                actual_latency_ms=None,
                actual_input_tokens=None,
                actual_output_tokens=None,
                estimated_cost=None,
                actual_cost=None,
                status="INFEASIBLE",
                error_code="INFEASIBLE_CONTRACT",
                fallback_attempts=0,
            )
            return RoutingExecuteResponse(
                success=False,
                execution_id=exec_log["id"],
                contract_id=ranking.contract_id,
                contract_name=ranking.contract_name,
                contract_version=ranking.contract_version,
                task_category=ranking.task_category,
                prompt=request.prompt,
                routing_status="INFEASIBLE",
                selected_model=None,
                provider=None,
                response=None,
                ranking_score=None,
                execution_metrics=ExecutionMetrics(
                    estimated_input_tokens=est_in,
                    estimated_output_tokens=est_out,
                    execution_status="INFEASIBLE",
                    fallback_attempts=0,
                ),
                fallback_history=[],
                ranked_models=[],
                rejected_models=ranking.rejected_models,
                total_models_evaluated=ranking.total_models_evaluated,
            )

        # E-H: Select highest-ranked eligible model and execute (with contract-permitted fallback only)
        fallback_history: list[FallbackAttempt] = []
        last_error: AtlasError | None = None

        for idx, candidate in enumerate(ranking.ranked_models):
            model_record = await self._db.get_model(candidate.model_id)
            if model_record is None:
                continue

            adapter_id = resolve_adapter_id(candidate.provider)
            provider_model_id = str(model_record["provider_model_id"])

            started = time.perf_counter()
            try:
                adapter = self._registry.get(adapter_id)
                result = await adapter.generate_text(
                    GenerateTextInput(
                        message=request.prompt,
                        model=provider_model_id,
                    )
                )
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

                actual_cost: float | None = None
                if result.input_tokens is not None and result.output_tokens is not None:
                    actual_cost = calculate_estimated_cost(
                        estimated_input_tokens=result.input_tokens,
                        estimated_output_tokens=result.output_tokens,
                        input_price_per_million=float(model_record["input_price_per_million_tokens"]),
                        output_price_per_million=float(model_record["output_price_per_million_tokens"]),
                    )

                exec_log = await self._db.record_execution_log(
                    contract_id=ranking.contract_id,
                    contract_version=ranking.contract_version,
                    selected_model_id=candidate.model_id,
                    provider=result.provider,
                    provider_model_id=result.model,
                    task_category=ranking.task_category,
                    actual_latency_ms=elapsed_ms,
                    actual_input_tokens=result.input_tokens,
                    actual_output_tokens=result.output_tokens,
                    estimated_cost=candidate.estimated_cost,
                    actual_cost=actual_cost,
                    status="SUCCEEDED",
                    error_code=None,
                    fallback_attempts=len(fallback_history),
                )

                return RoutingExecuteResponse(
                    success=True,
                    execution_id=exec_log["id"],
                    contract_id=ranking.contract_id,
                    contract_name=ranking.contract_name,
                    contract_version=ranking.contract_version,
                    task_category=ranking.task_category,
                    prompt=request.prompt,
                    routing_status="EXECUTED",
                    selected_model=SelectedModelSummary(
                        model_id=candidate.model_id,
                        model_name=candidate.model_name,
                        provider=result.provider,
                        provider_model_id=result.model,
                        rank=candidate.rank,
                    ),
                    provider=result.provider,
                    response=result.response,
                    ranking_score=candidate.total_score,
                    execution_metrics=ExecutionMetrics(
                        selected_provider=result.provider,
                        selected_model=result.model,
                        actual_latency_ms=elapsed_ms,
                        estimated_input_tokens=est_in,
                        estimated_output_tokens=est_out,
                        actual_input_tokens=result.input_tokens,
                        actual_output_tokens=result.output_tokens,
                        estimated_cost=candidate.estimated_cost,
                        actual_cost=actual_cost,
                        execution_status="SUCCEEDED",
                        fallback_attempts=len(fallback_history),
                    ),
                    fallback_history=fallback_history,
                    ranked_models=ranking.ranked_models,
                    rejected_models=ranking.rejected_models,
                    total_models_evaluated=ranking.total_models_evaluated,
                )
            except AtlasError as exc:
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
                last_error = exc
                fallback_history.append(
                    FallbackAttempt(
                        model_id=candidate.model_id,
                        provider=adapter_id,
                        provider_model_id=provider_model_id,
                        rank=candidate.rank,
                        error_code=exc.code,
                        error_message=exc.message,
                        latency_ms=elapsed_ms,
                    )
                )

                is_last_candidate = idx == len(ranking.ranked_models) - 1
                is_non_retryable = exc.code in _NON_RETRYABLE_CODES
                if not allow_fallback or is_non_retryable or is_last_candidate:
                    break

        assert last_error is not None
        failed_log = await self._db.record_execution_log(
            contract_id=ranking.contract_id,
            contract_version=ranking.contract_version,
            selected_model_id=fallback_history[-1].model_id if fallback_history else None,
            provider=fallback_history[-1].provider if fallback_history else None,
            provider_model_id=fallback_history[-1].provider_model_id if fallback_history else None,
            task_category=ranking.task_category,
            actual_latency_ms=sum(a.latency_ms for a in fallback_history),
            actual_input_tokens=None,
            actual_output_tokens=None,
            estimated_cost=None,
            actual_cost=None,
            status="FAILED",
            error_code=last_error.code,
            fallback_attempts=max(0, len(fallback_history) - 1),
        )

        merged_details: dict[str, object] = dict(last_error.details or {})
        merged_details["execution_id"] = failed_log["id"]
        merged_details["fallback_history"] = [a.model_dump() for a in fallback_history]

        raise AtlasError(
            message=last_error.message,
            status_code=last_error.status_code,
            code=last_error.code,
            details=merged_details,
        )
