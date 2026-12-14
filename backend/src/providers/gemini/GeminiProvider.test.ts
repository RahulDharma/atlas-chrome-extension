import { describe, expect, it, vi } from 'vitest';
import { AppError } from '../../middleware/error.middleware.js';
import { GeminiProvider, type GeminiClientLike } from './GeminiProvider.js';

describe('GeminiProvider (mocked SDK)', () => {
  it('throws PROVIDER_NOT_CONFIGURED when API key is missing and no client is injected', () => {
    expect(
      () => new GeminiProvider({ apiKey: '', model: 'gemini-2.5-flash' }),
    ).toThrowError(AppError);
  });

  it('normalizes and returns generated text from the mocked SDK', async () => {
    const mockClient: GeminiClientLike = {
      models: {
        generateContent: vi.fn().mockResolvedValue({
          text: '  Promises represent eventual completion or failure.  ',
        }),
      },
    };

    const provider = new GeminiProvider({
      model: 'gemini-2.5-flash',
      client: mockClient,
    });

    const result = await provider.generateText({
      message: 'Explain JavaScript promises',
    });

    expect(result).toEqual({
      provider: 'gemini',
      model: 'gemini-2.5-flash',
      response: 'Promises represent eventual completion or failure.',
    });
    expect(mockClient.models.generateContent).toHaveBeenCalledWith(
      expect.objectContaining({
        model: 'gemini-2.5-flash',
        contents: 'Explain JavaScript promises',
      }),
    );
  });

  it('supports requested model override while preserving default model', async () => {
    const mockClient: GeminiClientLike = {
      models: {
        generateContent: vi.fn().mockResolvedValue({
          text: 'Response from overridden model.',
        }),
      },
    };

    const provider = new GeminiProvider({
      model: 'gemini-2.5-flash',
      client: mockClient,
    });

    const result = await provider.generateText({
      message: 'Use pro model',
      model: 'gemini-2.5-pro',
    });

    expect(result).toEqual({
      provider: 'gemini',
      model: 'gemini-2.5-pro',
      response: 'Response from overridden model.',
    });
    expect(mockClient.models.generateContent).toHaveBeenCalledWith(
      expect.objectContaining({
        model: 'gemini-2.5-pro',
        contents: 'Use pro model',
      }),
    );
  });

  it('throws safe PROVIDER_EMPTY_RESPONSE when SDK returns empty text', async () => {
    const mockClient: GeminiClientLike = {
      models: {
        generateContent: vi.fn().mockResolvedValue({ text: '   ' }),
      },
    };

    const provider = new GeminiProvider({
      model: 'gemini-2.5-flash',
      client: mockClient,
    });

    await expect(
      provider.generateText({ message: 'Hello' }),
    ).rejects.toMatchObject({
      statusCode: 502,
      code: 'PROVIDER_EMPTY_RESPONSE',
    });
  });

  it('wraps raw SDK errors in a safe PROVIDER_ERROR without leaking details', async () => {
    const mockClient: GeminiClientLike = {
      models: {
        generateContent: vi
          .fn()
          .mockRejectedValue(new Error('Raw internal SDK secret error')),
      },
    };

    const provider = new GeminiProvider({
      model: 'gemini-2.5-flash',
      client: mockClient,
    });

    await expect(
      provider.generateText({ message: 'Hello' }),
    ).rejects.toMatchObject({
      statusCode: 502,
      code: 'PROVIDER_ERROR',
      message: 'AI provider request failed',
    });
  });

  it('throws PROVIDER_TIMEOUT when request exceeds timeoutMs', async () => {
    const mockClient: GeminiClientLike = {
      models: {
        generateContent: vi.fn(
          ({ config }) =>
            new Promise((_resolve, reject) => {
              config?.abortSignal?.addEventListener('abort', () => {
                const abortErr = new Error('Aborted');
                abortErr.name = 'AbortError';
                reject(abortErr);
              });
            }),
        ),
      },
    };

    const provider = new GeminiProvider({
      model: 'gemini-2.5-flash',
      timeoutMs: 25,
      client: mockClient,
    });

    await expect(
      provider.generateText({ message: 'Slow request' }),
    ).rejects.toMatchObject({
      statusCode: 504,
      code: 'PROVIDER_TIMEOUT',
    });
  });
});
