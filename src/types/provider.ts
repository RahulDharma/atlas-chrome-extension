export type ProviderId = 'openai' | 'gemini' | 'anthropic';

export type IntegrationStatus = 'not_connected';

export interface ProviderInfo {
  id: ProviderId;
  name: string;
  vendor: string;
  description: string;
  status: IntegrationStatus;
  capabilities: string[];
  accentColor: string;
}

export interface ModelOptionPlaceholder {
  id: string;
  label: string;
  providerId: ProviderId | 'auto';
  description: string;
}
