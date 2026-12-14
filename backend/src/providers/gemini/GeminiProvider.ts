import { GoogleGenAI } from '@google/genai';
import { env } from '../../config/env.js';
import { AppError } from '../../middleware/error.middleware.js';
import type {
  AIProvider,
  GenerateTextInput,
  GenerateTextResult,
} from '../AIProvider.js';

export interface GeminiClientLike {
  models: {
    generateContent(params: {
      model: string;
      contents: string;
      config?: {
        abortSignal?: AbortSignal;
      };
    }): Promise<{ text?: string | null }>;
  };
}

export interface GeminiProviderOptions {
  apiKey?: string;
  model?: string;
  timeoutMs?: number;
  client?: GeminiClientLike;
}

export class GeminiProvider implements AIProvider {
  public readonly name = 'gemini';
  private readonly model: string;
  private readonly timeoutMs: number;
  private readonly client: GeminiClientLike;

  constructor(options: GeminiProviderOptions = {}) {
    const apiKey = options.apiKey ?? env.geminiApiKey;
    const model = options.model ?? env.geminiModel;
    const timeoutMs = options.timeoutMs ?? env.geminiTimeoutMs;

    if (!options.client && (!apiKey || apiKey === 'your_gemini_api_key_here')) {
      throw new AppError(
        'Gemini provider is not configured',
        503,
        'PROVIDER_NOT_CONFIGURED',
      );
    }

    if (!model) {
      throw new AppError(
        'Gemini model is not configured',
        503,
        'PROVIDER_NOT_CONFIGURED',
      );
    }

    this.model = model;
    this.timeoutMs = timeoutMs;
    this.client = options.client ?? new GoogleGenAI({ apiKey });
  }

  async generateText(input: GenerateTextInput): Promise<GenerateTextResult> {
    const requestedModel = input.model?.trim() || this.model;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      controller.abort();
    }, this.timeoutMs);

    try {
      const result = await this.client.models.generateContent({
        model: requestedModel,
        contents: input.message,
        config: {
          abortSignal: controller.signal,
        },
      });

      const normalized = typeof result.text === 'string' ? result.text.trim() : '';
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

      if (controller.signal.aborted || (err instanceof Error && err.name === 'AbortError')) {
        throw new AppError(
          'AI provider request timed out',
          504,
          'PROVIDER_TIMEOUT',
        );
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
