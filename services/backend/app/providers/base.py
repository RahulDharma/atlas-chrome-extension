from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

ProviderType = Literal["cloud", "local", "gateway"]
AdapterStatus = Literal["configured", "not_configured"]


class AtlasError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 500,
        code: str = "INTERNAL_ERROR",
        details: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


@dataclass(frozen=True)
class ProviderMetadata:
    id: str
    name: str
    configured: bool
    default_model: str
    type: ProviderType
    adapter_status: AdapterStatus | None = None
    supported_features: tuple[str, ...] = field(default_factory=lambda: ("chat",))

    def resolved_adapter_status(self) -> AdapterStatus:
        if self.adapter_status is not None:
            return self.adapter_status
        return "configured" if self.configured else "not_configured"


@dataclass(frozen=True)
class GenerateTextInput:
    message: str
    model: str | None = None


@dataclass(frozen=True)
class GenerateTextResult:
    provider: str
    model: str
    response: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class AIProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique provider identifier (e.g., 'gemini', 'nvidia', 'openrouter', 'groq')."""

    @abstractmethod
    async def generate_text(self, input_data: GenerateTextInput) -> GenerateTextResult:
        """Generate a normalized text response for the given prompt."""
