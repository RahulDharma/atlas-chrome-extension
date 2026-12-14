import { AppError } from '../middleware/error.middleware.js';
import type {
  GenerateTextResult,
  ProviderSelection,
} from '../providers/AIProvider.js';
import {
  createDefaultProviderRegistry,
  type ProviderRegistry,
} from '../providers/ProviderRegistry.js';

export interface ChatReplyInput {
  message: string;
  provider?: ProviderSelection;
  model?: string;
}

export class ChatService {
  private readonly registry: ProviderRegistry;

  constructor(registry: ProviderRegistry = createDefaultProviderRegistry()) {
    this.registry = registry;
  }

  async generateReply(input: ChatReplyInput | string): Promise<GenerateTextResult> {
    const normalizedInput: ChatReplyInput =
      typeof input === 'string' ? { message: input } : input;

    if (normalizedInput.provider === 'auto') {
      throw new AppError(
        'Automatic model routing is not implemented yet',
        501,
        'NOT_IMPLEMENTED',
      );
    }

    const provider = normalizedInput.provider
      ? this.registry.get(normalizedInput.provider)
      : this.registry.getDefault();

    return provider.generateText({
      message: normalizedInput.message,
      model: normalizedInput.model,
    });
  }
}
