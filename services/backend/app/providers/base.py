from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

ProviderType = Literal["cloud", "local"]


class AtlasError(Exception):
    def __init__(self, message: str, status_code: int = 500, code: str = "INTERNAL_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


@dataclass(frozen=True)
class ProviderMetadata:
    id: str
    name: str
    configured: bool
    default_model: str
    type: ProviderType


@dataclass(frozen=True)
class GenerateTextInput:
    message: str
    model: str | None = None


@dataclass(frozen=True)
class GenerateTextResult:
    provider: str
    model: str
    response: str


class AIProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique provider identifier (e.g., 'gemini')."""

    @abstractmethod
    async def generate_text(self, input_data: GenerateTextInput) -> GenerateTextResult:
        """Generate a normalized text response for the given prompt."""
