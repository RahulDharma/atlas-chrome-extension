from collections.abc import Callable
from dataclasses import dataclass

from app.core.config import Settings
from app.providers.base import AIProvider, AtlasError, ProviderMetadata
from app.providers.gemini import GeminiProvider
from app.providers.groq import GroqProvider
from app.providers.nvidia import NvidiaProvider, is_decision_model
from app.providers.openrouter import OpenRouterProvider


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
        if metadata.id in self._entries:
            raise ValueError(f'Provider "{metadata.id}" is already registered')
        self._entries[metadata.id] = _ProviderEntry(metadata=metadata, factory=factory)

    def get_metadata(self, provider_id: str) -> ProviderMetadata | None:
        entry = self._entries.get(provider_id)
        return entry.metadata if entry is not None else None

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
            adapter_status="configured" if gemini_configured else "not_configured",
            supported_features=("chat",),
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

    nvidia_configured = settings.is_nvidia_configured()
    has_nvidia_chat = bool(settings.nvidia_chat_model.strip())
    if is_decision_model(settings.nvidia_model):
        nvidia_features = ("decision", "chat") if has_nvidia_chat else ("decision",)
    else:
        nvidia_features = ("chat",)

    registry.register(
        metadata=ProviderMetadata(
            id="nvidia",
            name="NVIDIA",
            configured=nvidia_configured,
            default_model=settings.nvidia_model,
            type="cloud",
            adapter_status="configured" if nvidia_configured else "not_configured",
            supported_features=nvidia_features,
        ),
        factory=(
            lambda: NvidiaProvider(
                api_key=settings.nvidia_api_key,
                default_model=settings.nvidia_model,
                chat_model=settings.nvidia_chat_model,
                base_url=settings.nvidia_base_url,
                timeout_seconds=settings.provider_timeout_seconds,
            )
        )
        if nvidia_configured
        else None,
    )

    openrouter_configured = settings.is_openrouter_configured()
    registry.register(
        metadata=ProviderMetadata(
            id="openrouter",
            name="OpenRouter",
            configured=openrouter_configured,
            default_model=settings.openrouter_model,
            type="gateway",
            adapter_status="configured" if openrouter_configured else "not_configured",
            supported_features=("chat", "multi_model_gateway"),
        ),
        factory=(
            lambda: OpenRouterProvider(
                api_key=settings.openrouter_api_key,
                default_model=settings.openrouter_model,
                base_url=settings.openrouter_base_url,
                timeout_seconds=settings.provider_timeout_seconds,
            )
        )
        if openrouter_configured
        else None,
    )

    groq_configured = settings.is_groq_configured()
    registry.register(
        metadata=ProviderMetadata(
            id="groq",
            name="Groq",
            configured=groq_configured,
            default_model=settings.groq_model,
            type="cloud",
            adapter_status="configured" if groq_configured else "not_configured",
            supported_features=("chat",),
        ),
        factory=(
            lambda: GroqProvider(
                api_key=settings.groq_api_key,
                default_model=settings.groq_model,
                base_url=settings.groq_base_url,
                timeout_seconds=settings.provider_timeout_seconds,
            )
        )
        if groq_configured
        else None,
    )

    return registry
