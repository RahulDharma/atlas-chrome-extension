import { describe, expect, it, vi } from 'vitest';
import type { AIProvider } from './AIProvider.js';
import { ProviderRegistry } from './ProviderRegistry.js';

describe('ProviderRegistry', () => {
  it('registers, looks up, and returns the default provider', () => {
    const registry = new ProviderRegistry('gemini');
    const mockGemini: AIProvider = {
      name: 'gemini',
      generateText: vi.fn(),
    };

    registry.register({
      metadata: {
        id: 'gemini',
        name: 'Google Gemini',
        configured: true,
        defaultModel: 'gemini-2.5-flash',
        type: 'cloud',
      },
      createProvider: () => mockGemini,
    });

    expect(registry.get('gemini')).toBe(mockGemini);
    expect(registry.getDefault()).toBe(mockGemini);
  });

  it('throws PROVIDER_NOT_FOUND when looking up an unregistered provider', () => {
    const registry = new ProviderRegistry('gemini');

    expect(() => registry.get('openai')).toThrowError(
      expect.objectContaining({
        statusCode: 404,
        code: 'PROVIDER_NOT_FOUND',
      }),
    );
  });

  it('throws PROVIDER_NOT_CONFIGURED when provider is registered as unconfigured', () => {
    const registry = new ProviderRegistry('gemini');

    registry.register({
      metadata: {
        id: 'openai',
        name: 'OpenAI',
        configured: false,
        defaultModel: 'gpt-4o-mini',
        type: 'cloud',
      },
    });

    expect(() => registry.get('openai')).toThrowError(
      expect.objectContaining({
        statusCode: 503,
        code: 'PROVIDER_NOT_CONFIGURED',
      }),
    );
  });

  it('lists safe provider metadata without secrets', () => {
    const registry = new ProviderRegistry('gemini');
    registry.register({
      metadata: {
        id: 'gemini',
        name: 'Google Gemini',
        configured: true,
        defaultModel: 'gemini-2.5-flash',
        type: 'cloud',
      },
      createProvider: () => ({ name: 'gemini', generateText: vi.fn() }),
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

    expect(registry.listProviders()).toEqual([
      {
        id: 'gemini',
        name: 'Google Gemini',
        configured: true,
        defaultModel: 'gemini-2.5-flash',
        type: 'cloud',
      },
      {
        id: 'ollama',
        name: 'Ollama (Local)',
        configured: false,
        defaultModel: 'llama3.2',
        type: 'local',
      },
    ]);
  });
});
