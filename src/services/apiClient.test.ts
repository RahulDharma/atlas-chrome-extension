import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiClient, ApiClientError } from '@/services/apiClient';

describe('apiClient (mocked fetch)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('throws ApiClientError with INVALID_JSON when backend returns non-JSON', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response('not json', { status: 500 }),
    );

    await expect(apiClient.checkHealth()).rejects.toMatchObject({
      name: 'ApiClientError',
      code: 'INVALID_JSON',
      statusCode: 500,
    });
  });

  it('throws ApiClientError with CONNECTION_ERROR on network failure', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new TypeError('Failed to fetch'));

    await expect(apiClient.sendChatMessage('hi')).rejects.toBeInstanceOf(ApiClientError);
  });

  it('fetches safe provider metadata from GET /api/providers', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          success: true,
          providers: [
            {
              id: 'gemini',
              name: 'Google Gemini',
              configured: true,
              defaultModel: 'gemini-2.5-flash',
              type: 'cloud',
            },
          ],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    );

    const res = await apiClient.getProviders();
    expect(res.success).toBe(true);
    expect(res.providers).toHaveLength(1);
    expect(res.providers[0]?.id).toBe('gemini');
  });
});
