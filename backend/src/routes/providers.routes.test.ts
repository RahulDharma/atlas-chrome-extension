import request from 'supertest';
import { describe, expect, it, vi } from 'vitest';
import { createApp } from '../app.js';
import { ProviderRegistry } from '../providers/ProviderRegistry.js';

describe('GET /api/providers', () => {
  it('returns safe provider metadata without API keys', async () => {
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
        id: 'openai',
        name: 'OpenAI',
        configured: false,
        defaultModel: 'gpt-4o-mini',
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

    const app = createApp({ providerRegistry: registry });
    const res = await request(app).get('/api/providers');

    expect(res.status).toBe(200);
    expect(res.body).toEqual({
      success: true,
      providers: [
        {
          id: 'gemini',
          name: 'Google Gemini',
          configured: true,
          defaultModel: 'gemini-2.5-flash',
          type: 'cloud',
        },
        {
          id: 'openai',
          name: 'OpenAI',
          configured: false,
          defaultModel: 'gpt-4o-mini',
          type: 'cloud',
        },
        {
          id: 'ollama',
          name: 'Ollama (Local)',
          configured: false,
          defaultModel: 'llama3.2',
          type: 'local',
        },
      ],
    });
    expect(JSON.stringify(res.body)).not.toContain('API_KEY');
  });
});
