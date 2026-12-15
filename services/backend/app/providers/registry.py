from collections.abc import Callable
from dataclasses import dataclass

from app.core.config import Settings
from app.providers.base import AIProvider, AtlasError, ProviderMetadata
from app.providers.gemini import GeminiProvider


@dataclass
class _ProviderEntry:
    metadata: ProviderMetadata
    factory: Callable[[], AIProvider] | None = None
    instance: AIProvider | None = None


class ProviderRegistry:
    def __init__(self, default_provider_id: str = "gemini") -> None:
        self._entries: dict[str, _ProviderEntry] = {}
        self._default_provider_id = default_provider_id

    def register(
        self,
        metadata: ProviderMetadata,
        factory: Callable[[], AIProvider] | None = None,
    ) -> None:
        self._entries[metadata.id] = _ProviderEntry(metadata=metadata, factory=factory)

    def get(self, provider_id: str) -> AIProvider:
        entry = self._entries.get(provider_id)
        if entry is None:
            raise AtlasError(
                message=f'Provider "{provider_id}" is not registered',
                status_code=404,
                code="PROVIDER_NOT_FOUND",
            )

        if not entry.metadata.configured or entry.factory is None:
            raise AtlasError(
                message=f"{entry.metadata.name} provider is not configured",
                status_code=503,
                code="PROVIDER_NOT_CONFIGURED",
            )

        if entry.instance is None:
            entry.instance = entry.factory()

        return entry.instance

    def get_default(self) -> AIProvider:
        return self.get(self._default_provider_id)

    def list_providers(self) -> list[ProviderMetadata]:
        return [entry.metadata for entry in self._entries.values()]


def create_default_registry(settings: Settings) -> ProviderRegistry:
    registry = ProviderRegistry(default_provider_id="gemini")
    gemini_configured = settings.is_gemini_configured()

    registry.register(
        metadata=ProviderMetadata(
            id="gemini",
            name="Google Gemini",
            configured=gemini_configured,
            default_model=settings.gemini_model,
            type="cloud",
        ),
        factory=(
            lambda: GeminiProvider(
                api_key=settings.gemini_api_key,
                default_model=settings.gemini_model,
                timeout_seconds=settings.gemini_timeout_seconds,
            )
        )
        if gemini_configured
        else None,
    )

    return registry
