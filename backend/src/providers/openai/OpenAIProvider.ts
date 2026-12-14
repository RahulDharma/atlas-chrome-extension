import OpenAI from 'openai';
import { env } from '../../config/env.js';
import { AppError } from '../../middleware/error.middleware.js';
import type {
  AIProvider,
  GenerateTextInput,
  GenerateTextResult,
} from '../AIProvider.js';

export interface OpenAIClientLike {
  chat: {
    completions: {
      create(
        params: {
          model: string;
          messages: Array<{ role: 'user' | 'system' | 'assistant'; content: string }>;
        },
        options?: {
          signal?: AbortSignal;
        },
      ): Promise<{
        choices?: Array<{
          message?: {
            content?: string | null;
          };
        }>;
      }>;
    };
  };
}

export interface OpenAIProviderOptions {
  apiKey?: string;
  model?: string;
  timeoutMs?: number;
  client?: OpenAIClientLike;
}

export class OpenAIProvider implements AIProvider {
  public readonly name = 'openai';
  private readonly model: string;
  private readonly timeoutMs: number;
  private readonly client: OpenAIClientLike;

  constructor(options: OpenAIProviderOptions = {}) {
    const apiKey = options.apiKey ?? env.openaiApiKey;
    const model = options.model ?? env.openaiModel;
    const timeoutMs = options.timeoutMs ?? env.openaiTimeoutMs;

    if (!options.client && (!apiKey || apiKey === 'your_openai_api_key_here')) {
      throw new AppError(
        'OpenAI provider is not configured',
        503,
        'PROVIDER_NOT_CONFIGURED',
      );
    }

    if (!model) {
      throw new AppError(
        'OpenAI model is not configured',
        503,
        'PROVIDER_NOT_CONFIGURED',
      );
    }

    this.model = model;
    this.timeoutMs = timeoutMs;
    this.client =
      options.client ??
      (new OpenAI({ apiKey }) as unknown as OpenAIClientLike);
  }

  async generateText(input: GenerateTextInput): Promise<GenerateTextResult> {
    const requestedModel = input.model?.trim() || this.model;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      controller.abort();
    }, this.timeoutMs);

    try {
      const result = await this.client.chat.completions.create(
        {
          model: requestedModel,
          messages: [{ role: 'user', content: input.message }],
        },
        {
          signal: controller.signal,
        },
      );

      const content = result.choices?.[0]?.message?.content;
      const normalized = typeof content === 'string' ? content.trim() : '';
      if (!normalized) {
        throw new AppError(
          'AI provider returned an empty response',
          502,
          'PROVIDER_EMPTY_RESPONSE',
        );
      }

      return {
        provider: this.name,
        model: requestedModel,
        response: normalized,
      };
    } catch (err) {
      if (err instanceof AppError) {
        throw err;
      }

      if (
        controller.signal.aborted ||
        (err instanceof Error && err.name === 'AbortError')
      ) {
        throw new AppError(
          'AI provider request timed out',
          504,
          'PROVIDER_TIMEOUT',
        );
      }

      if (env.nodeEnv === 'development') {
        logDevelopmentOpenAIDiagnostics(err);
      }

      throw new AppError(
        'AI provider request failed',
        502,
        'PROVIDER_ERROR',
      );
    } finally {
      clearTimeout(timer);
    }
  }
}

function logDevelopmentOpenAIDiagnostics(err: unknown): void {
  const record =
    typeof err === 'object' && err !== null
      ? (err as Record<string, unknown>)
      : {};

  const status = typeof record.status === 'number' ? record.status : undefined;
  const code =
    typeof record.code === 'string' || typeof record.code === 'number'
      ? record.code
      : undefined;
  const type = typeof record.type === 'string' ? record.type : undefined;
  const requestId =
    typeof record.requestID === 'string'
      ? record.requestID
      : typeof record.request_id === 'string'
        ? record.request_id
        : undefined;
  const name = err instanceof Error ? err.name : 'UnknownError';

  console.error('[atlas-backend][dev][openai] Provider failure diagnostics:', {
    name,
    status,
    code,
    type,
    requestId,
  });
}
