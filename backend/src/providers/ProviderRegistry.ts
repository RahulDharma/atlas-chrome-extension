import { env } from '../config/env.js';
import { AppError } from '../middleware/error.middleware.js';
import type { AIProvider, ProviderId, ProviderMetadata } from './AIProvider.js';
import { GeminiProvider } from './gemini/GeminiProvider.js';
import { OpenAIProvider } from './openai/OpenAIProvider.js';

export interface ProviderRegistration {
  metadata: ProviderMetadata;
  createProvider?: () => AIProvider;
}

interface StoredProviderEntry {
  metadata: ProviderMetadata;
  createProvider?: () => AIProvider;
  instance?: AIProvider;
}

export class ProviderRegistry {
  private readonly entries = new Map<ProviderId, StoredProviderEntry>();
  private readonly defaultProviderId: ProviderId;

  constructor(defaultProviderId: ProviderId = 'gemini') {
    this.defaultProviderId = defaultProviderId;
  }

  register(registration: ProviderRegistration): void {
    this.entries.set(registration.metadata.id, {
      metadata: { ...registration.metadata },
      createProvider: registration.createProvider,
    });
  }

  get(id: ProviderId): AIProvider {
    const entry = this.entries.get(id);
    if (!entry) {
      throw new AppError(
        `Provider "${id}" is not registered`,
        404,
        'PROVIDER_NOT_FOUND',
      );
    }

    if (!entry.metadata.configured || !entry.createProvider) {
      throw new AppError(
        `${entry.metadata.name} provider is not configured`,
        503,
        'PROVIDER_NOT_CONFIGURED',
      );
    }

    if (!entry.instance) {
      entry.instance = entry.createProvider();
    }

    return entry.instance;
  }

  getDefault(): AIProvider {
    return this.get(this.defaultProviderId);
  }

  listProviders(): ProviderMetadata[] {
    return Array.from(this.entries.values()).map((entry) => ({
      id: entry.metadata.id,
      name: entry.metadata.name,
      configured: entry.metadata.configured,
      defaultModel: entry.metadata.defaultModel,
      type: entry.metadata.type,
    }));
  }
}

export function createDefaultProviderRegistry(): ProviderRegistry {
  const registry = new ProviderRegistry('gemini');
  const isGeminiConfigured = Boolean(
    env.geminiApiKey && env.geminiApiKey !== 'your_gemini_api_key_here',
  );
  const isOpenAIConfigured = Boolean(
    env.openaiApiKey && env.openaiApiKey !== 'your_openai_api_key_here',
  );

  registry.register({
    metadata: {
      id: 'gemini',
      name: 'Google Gemini',
      configured: isGeminiConfigured,
      defaultModel: env.geminiModel,
      type: 'cloud',
    },
    createProvider: isGeminiConfigured ? () => new GeminiProvider() : undefined,
  });

  registry.register({
    metadata: {
      id: 'openai',
      name: 'OpenAI',
      configured: isOpenAIConfigured,
      defaultModel: env.openaiModel,
      type: 'cloud',
    },
    createProvider: isOpenAIConfigured ? () => new OpenAIProvider() : undefined,
  });

  registry.register({
    metadata: {
      id: 'anthropic',
      name: 'Anthropic Claude',
      configured: false,
      defaultModel: 'claude-3-5-sonnet-latest',
      type: 'cloud',
    },
  });

  registry.register({
    metadata: {
      id: 'ollama',
      name: 'Ollama (Local)',
      configured: false,
      defaultModel: 'llama3.2',
      type: 'local',
    },
  });

  return registry;
}
