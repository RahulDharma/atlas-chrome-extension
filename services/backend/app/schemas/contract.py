from pydantic import BaseModel, Field, field_validator, model_validator

WEIGHT_SUM_TOLERANCE = 1e-6


def _validate_non_empty_string_list(values: list[str], field_label: str) -> list[str]:
    cleaned: list[str] = []
    for item in values:
        trimmed = item.strip()
        if not trimmed:
            raise ValueError(f"{field_label} cannot contain empty values")
        cleaned.append(trimmed)
    return cleaned


class HardConstraints(BaseModel):
    max_cost_per_request: float = Field(..., ge=0.0)
    max_latency_ms: float = Field(..., gt=0.0)
    min_quality_score: float = Field(..., ge=0.0, le=1.0)
    allowed_providers: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    privacy_requirements: list[str] = Field(default_factory=list)
    allow_fallback: bool = Field(default=False)

    @field_validator("allowed_providers")
    @classmethod
    def validate_allowed_providers(cls, values: list[str]) -> list[str]:
        return _validate_non_empty_string_list(values, "allowed_providers")

    @field_validator("required_capabilities")
    @classmethod
    def validate_required_capabilities(cls, values: list[str]) -> list[str]:
        return _validate_non_empty_string_list(values, "required_capabilities")

    @field_validator("privacy_requirements")
    @classmethod
    def validate_privacy_requirements(cls, values: list[str]) -> list[str]:
        return _validate_non_empty_string_list(values, "privacy_requirements")


class SoftPreferences(BaseModel):
    cost_weight: float = Field(..., ge=0.0)
    latency_weight: float = Field(..., ge=0.0)
    quality_weight: float = Field(..., ge=0.0)

    @model_validator(mode="after")
    def validate_weights_sum_to_one(self) -> "SoftPreferences":
        total = self.cost_weight + self.latency_weight + self.quality_weight
        if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
            raise ValueError(
                f"Soft preference weights must sum to 1.0 (received {total:.6g})"
            )
        return self


class ContractCreateRequest(BaseModel):
    application_id: str = Field(..., max_length=128)
    contract_name: str = Field(..., max_length=200)
    hard_constraints: HardConstraints
    soft_preferences: SoftPreferences

    @field_validator("application_id")
    @classmethod
    def validate_application_id(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("application_id cannot be empty")
        return trimmed

    @field_validator("contract_name")
    @classmethod
    def validate_contract_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("contract_name cannot be empty")
        return trimmed


class ContractUpdateRequest(BaseModel):
    contract_name: str | None = Field(default=None, max_length=200)
    hard_constraints: HardConstraints
    soft_preferences: SoftPreferences

    @field_validator("contract_name")
    @classmethod
    def validate_optional_contract_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("contract_name cannot be empty")
        return trimmed


class ContractItem(BaseModel):
    id: str
    application_id: str
    contract_name: str
    version: int
    hard_constraints: HardConstraints
    soft_preferences: SoftPreferences
    created_at: str


class ContractResponse(BaseModel):
    success: bool = True
    contract: ContractItem


class ContractListResponse(BaseModel):
    success: bool = True
    contracts: list[ContractItem]
