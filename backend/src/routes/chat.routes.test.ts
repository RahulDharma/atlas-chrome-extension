import request from 'supertest';
import { describe, expect, it, vi } from 'vitest';
import { createApp } from '../app.js';
import { AppError } from '../middleware/error.middleware.js';
import type { AIProvider } from '../providers/AIProvider.js';
import { ProviderRegistry } from '../providers/ProviderRegistry.js';
import { GeminiProvider, type GeminiClientLike } from '../providers/gemini/GeminiProvider.js';

describe('POST /api/chat (mocked provider)', () => {
  it('returns 200 and normalized response format for valid request', async () => {
    const mockClient: GeminiClientLike = {
      models: {
        generateContent: vi.fn().mockResolvedValue({
          text: 'A Promise in JavaScript represents an asynchronous operation.',
        }),
      },
    };
    const provider = new GeminiProvider({
      model: 'gemini-2.5-flash',
      client: mockClient,
    });
    const app = createApp({ aiProvider: provider });

    const res = await request(app)
      .post('/api/chat')
      .send({ message: 'Explain JavaScript promises' });

    expect(res.status).toBe(200);
    expect(res.body).toEqual({
      success: true,
      provider: 'gemini',
      model: 'gemini-2.5-flash',
      response: 'A Promise in JavaScript represents an asynchronous operation.',
    });
  });

  it('rejects empty or whitespace-only message with 400', async () => {
    const provider: AIProvider = {
      name: 'gemini',
      generateText: vi.fn(),
    };
    const app = createApp({ aiProvider: provider });

    const res = await request(app).post('/api/chat').send({ message: '   ' });

    expect(res.status).toBe(400);
    expect(res.body).toMatchObject({
      status: 'error',
      code: 'VALIDATION_ERROR',
    });
    expect(provider.generateText).not.toHaveBeenCalled();
  });

  it('rejects invalid request body (missing or non-string message) with 400', async () => {
    const provider: AIProvider = {
      name: 'gemini',
      generateText: vi.fn(),
    };
    const app = createApp({ aiProvider: provider });

    const missingRes = await request(app).post('/api/chat').send({});
    expect(missingRes.status).toBe(400);
    expect(missingRes.body.code).toBe('VALIDATION_ERROR');

    const nonStringRes = await request(app).post('/api/chat').send({ message: 12345 });
    expect(nonStringRes.status).toBe(400);
    expect(nonStringRes.body.code).toBe('VALIDATION_ERROR');
  });

  it('rejects oversized message (> 10000 chars) with 400', async () => {
    const provider: AIProvider = {
      name: 'gemini',
      generateText: vi.fn(),
    };
    const app = createApp({ aiProvider: provider });

    const res = await request(app)
      .post('/api/chat')
      .send({ message: 'a'.repeat(10_001) });

    expect(res.status).toBe(400);
    expect(res.body).toMatchObject({
      status: 'error',
      code: 'VALIDATION_ERROR',
    });
    expect(provider.generateText).not.toHaveBeenCalled();
  });

  it('returns safe error response when provider fails', async () => {
    const provider: AIProvider = {
      name: 'gemini',
      generateText: vi
        .fn()
        .mockRejectedValue(
          new AppError('AI provider request failed', 502, 'PROVIDER_ERROR'),
        ),
    };
    const app = createApp({ aiProvider: provider });

    const res = await request(app)
      .post('/api/chat')
      .send({ message: 'Hello Gemini' });

    expect(res.status).toBe(502);
    expect(res.body).toEqual({
      status: 'error',
      code: 'PROVIDER_ERROR',
      message: 'AI provider request failed',
    });
  });

  it('supports explicit provider and model override via ProviderRegistry', async () => {
    const mockClient: GeminiClientLike = {
      models: {
        generateContent: vi.fn().mockResolvedValue({
          text: 'Overridden model reply.',
        }),
      },
    };
    const registry = new ProviderRegistry('gemini');
    registry.register({
      metadata: {
        id: 'gemini',
        name: 'Google Gemini',
        configured: true,
        defaultModel: 'gemini-2.5-flash',
        type: 'cloud',
      },
      createProvider: () =>
        new GeminiProvider({ model: 'gemini-2.5-flash', client: mockClient }),
    });

    const app = createApp({ providerRegistry: registry });
    const res = await request(app).post('/api/chat').send({
      message: 'Hello',
      provider: 'gemini',
      model: 'gemini-2.5-pro',
    });

    expect(res.status).toBe(200);
    expect(res.body).toEqual({
      success: true,
      provider: 'gemini',
      model: 'gemini-2.5-pro',
      response: 'Overridden model reply.',
    });
  });

  it('returns 501 NOT_IMPLEMENTED when provider is auto', async () => {
    const registry = new ProviderRegistry('gemini');
    const app = createApp({ providerRegistry: registry });

    const res = await request(app).post('/api/chat').send({
      message: 'Route automatically',
      provider: 'auto',
    });

    expect(res.status).toBe(501);
    expect(res.body).toEqual({
      status: 'error',
      code: 'NOT_IMPLEMENTED',
      message: 'Automatic model routing is not implemented yet',
    });
  });

  it('returns 503 PROVIDER_NOT_CONFIGURED when an unconfigured provider is requested', async () => {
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
    const app = createApp({ providerRegistry: registry });

    const res = await request(app).post('/api/chat').send({
      message: 'Hello OpenAI',
      provider: 'openai',
    });

    expect(res.status).toBe(503);
    expect(res.body).toEqual({
      status: 'error',
      code: 'PROVIDER_NOT_CONFIGURED',
      message: 'OpenAI provider is not configured',
    });
  });
});
