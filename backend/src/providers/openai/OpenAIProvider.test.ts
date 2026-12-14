import { describe, expect, it, vi } from 'vitest';
import { AppError } from '../../middleware/error.middleware.js';
import { OpenAIProvider, type OpenAIClientLike } from './OpenAIProvider.js';

describe('OpenAIProvider (mocked SDK)', () => {
  it('throws PROVIDER_NOT_CONFIGURED when API key is missing and no client is injected', () => {
    expect(
      () => new OpenAIProvider({ apiKey: '', model: 'gpt-4o-mini' }),
    ).toThrowError(
      expect.objectContaining({
        statusCode: 503,
        code: 'PROVIDER_NOT_CONFIGURED',
      }),
    );
  });

  it('normalizes and returns generated text from the mocked SDK', async () => {
    const mockClient: OpenAIClientLike = {
      chat: {
        completions: {
          create: vi.fn().mockResolvedValue({
            choices: [
              {
                message: {
                  content: '  Promises handle asynchronous operations cleanly.  ',
                },
              },
            ],
          }),
        },
      },
    };

    const provider = new OpenAIProvider({
      model: 'gpt-4o-mini',
      client: mockClient,
    });

    const result = await provider.generateText({
      message: 'Explain JavaScript promises',
    });

    expect(result).toEqual({
      provider: 'openai',
      model: 'gpt-4o-mini',
      response: 'Promises handle asynchronous operations cleanly.',
    });
    expect(mockClient.chat.completions.create).toHaveBeenCalledWith(
      {
        model: 'gpt-4o-mini',
        messages: [{ role: 'user', content: 'Explain JavaScript promises' }],
      },
      expect.objectContaining({
        signal: expect.any(AbortSignal),
      }),
    );
  });

  it('supports requested model override while preserving default model', async () => {
    const mockClient: OpenAIClientLike = {
      chat: {
        completions: {
          create: vi.fn().mockResolvedValue({
            choices: [{ message: { content: 'Response from gpt-4o.' } }],
          }),
        },
      },
    };

    const provider = new OpenAIProvider({
      model: 'gpt-4o-mini',
      client: mockClient,
    });

    const result = await provider.generateText({
      message: 'Use flagship model',
      model: 'gpt-4o',
    });

    expect(result).toEqual({
      provider: 'openai',
      model: 'gpt-4o',
      response: 'Response from gpt-4o.',
    });
    expect(mockClient.chat.completions.create).toHaveBeenCalledWith(
      {
        model: 'gpt-4o',
        messages: [{ role: 'user', content: 'Use flagship model' }],
      },
      expect.objectContaining({
        signal: expect.any(AbortSignal),
      }),
    );
  });

  it('throws PROVIDER_EMPTY_RESPONSE when SDK returns empty content', async () => {
    const mockClient: OpenAIClientLike = {
      chat: {
        completions: {
          create: vi.fn().mockResolvedValue({
            choices: [{ message: { content: '   ' } }],
          }),
        },
      },
    };

    const provider = new OpenAIProvider({
      model: 'gpt-4o-mini',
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
    const mockClient: OpenAIClientLike = {
      chat: {
        completions: {
          create: vi
            .fn()
            .mockRejectedValue(new Error('Raw OpenAI internal key error')),
        },
      },
    };

    const provider = new OpenAIProvider({
      model: 'gpt-4o-mini',
      client: mockClient,
    });

    await expect(
      provider.generateText({ message: 'Hello' }),
    ).rejects.toBeInstanceOf(AppError);

    await expect(
      provider.generateText({ message: 'Hello' }),
    ).rejects.toMatchObject({
      statusCode: 502,
      code: 'PROVIDER_ERROR',
      message: 'AI provider request failed',
    });
  });

  it('throws PROVIDER_TIMEOUT when request exceeds timeoutMs', async () => {
    const mockClient: OpenAIClientLike = {
      chat: {
        completions: {
          create: vi.fn(
            (_params, options) =>
              new Promise((_resolve, reject) => {
                options?.signal?.addEventListener('abort', () => {
                  const abortErr = new Error('Aborted');
                  abortErr.name = 'AbortError';
                  reject(abortErr);
                });
              }),
          ),
        },
      },
    };

    const provider = new OpenAIProvider({
      model: 'gpt-4o-mini',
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
