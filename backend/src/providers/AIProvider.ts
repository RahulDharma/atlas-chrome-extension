export type ProviderId = 'gemini' | 'openai' | 'anthropic' | 'ollama';

export type ProviderSelection = ProviderId | 'auto';

export type ProviderType = 'cloud' | 'local';

export interface ProviderMetadata {
  id: ProviderId;
  name: string;
  configured: boolean;
  defaultModel: string;
  type: ProviderType;
}

export interface GenerateTextInput {
  message: string;
  model?: string;
}

export interface GenerateTextResult {
  provider: string;
  model: string;
  response: string;
}

export interface AIProvider {
  readonly name: string;
  generateText(input: GenerateTextInput): Promise<GenerateTextResult>;
}
