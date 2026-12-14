import { BACKEND_BASE_URL } from '@/configuration/appConfig';

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
  uptimeSeconds: number;
  timestamp: string;
}

export type ApiProviderId = 'gemini' | 'openai' | 'anthropic' | 'ollama';
export type ApiProviderSelection = ApiProviderId | 'auto';
export type ApiProviderType = 'cloud' | 'local';

export interface ProviderMetadataItem {
  id: ApiProviderId;
  name: string;
  configured: boolean;
  defaultModel: string;
  type: ApiProviderType;
}

export interface ProvidersResponse {
  success: boolean;
  providers: ProviderMetadataItem[];
}

export interface ChatRequest {
  message: string;
  provider?: ApiProviderSelection;
  model?: string;
}

export interface ChatResponse {
  success: boolean;
  provider: string;
  model: string;
  response: string;
}

interface ApiErrorPayload {
  status?: string;
  code?: string;
  message?: string;
}

export class ApiClientError extends Error {
  public readonly statusCode?: number;
  public readonly code?: string;

  constructor(message: string, statusCode?: number, code?: string) {
    super(message);
    this.name = 'ApiClientError';
    this.statusCode = statusCode;
    this.code = code;
  }
}

const HEALTH_TIMEOUT_MS = 5000;
const CHAT_TIMEOUT_MS = 35000;

async function requestJson<T>(
  path: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => {
    controller.abort();
  }, timeoutMs);

  let response: Response;
  try {
    response = await fetch(`${BACKEND_BASE_URL}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init.headers ?? {}),
      },
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    if (err instanceof Error && err.name === 'AbortError') {
      throw new ApiClientError('Request to ATLAS backend timed out.', 504, 'TIMEOUT');
    }
    throw new ApiClientError(
      `Unable to reach ATLAS backend at ${BACKEND_BASE_URL}. Ensure the backend server is running.`,
      undefined,
      'CONNECTION_ERROR',
    );
  } finally {
    clearTimeout(timer);
  }

  let parsed: unknown;
  try {
    parsed = await response.json();
  } catch {
    throw new ApiClientError(
      `Invalid JSON response from ATLAS backend (HTTP ${response.status}).`,
      response.status,
      'INVALID_JSON',
    );
  }

  if (!response.ok) {
    const errorPayload = parsed as ApiErrorPayload;
    const message =
      typeof errorPayload?.message === 'string' && errorPayload.message.trim()
        ? errorPayload.message
        : `Backend request failed with status ${response.status}.`;
    throw new ApiClientError(message, response.status, errorPayload?.code);
  }

  return parsed as T;
}

export const apiClient = {
  async checkHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>(
      '/api/health',
      { method: 'GET' },
      HEALTH_TIMEOUT_MS,
    );
  },

  async getProviders(): Promise<ProvidersResponse> {
    return requestJson<ProvidersResponse>(
      '/api/providers',
      { method: 'GET' },
      HEALTH_TIMEOUT_MS,
    );
  },

  async sendChatMessage(
    message: string,
    options?: { provider?: ApiProviderSelection; model?: string },
  ): Promise<ChatResponse> {
    const payload: ChatRequest = {
      message,
      ...(options?.provider ? { provider: options.provider } : {}),
      ...(options?.model ? { model: options.model } : {}),
    };
    return requestJson<ChatResponse>(
      '/api/chat',
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      },
      CHAT_TIMEOUT_MS,
    );
  },
};
