import type { ModelOptionPlaceholder, ProviderInfo } from '@/types';

export const PROVIDERS: ProviderInfo[] = [
  {
    id: 'openai',
    name: 'OpenAI',
    vendor: 'OpenAI',
    description:
      'General-purpose reasoning, code generation, and structured output models.',
    status: 'not_connected',
    capabilities: ['Reasoning', 'Coding', 'Structured Output'],
    accentColor: 'emerald',
  },
  {
    id: 'gemini',
    name: 'Google Gemini',
    vendor: 'Google DeepMind',
    description:
      'Multimodal understanding, long-context analysis, and fast synthesis.',
    status: 'not_connected',
    capabilities: ['Long Context', 'Multimodal', 'Fast Inference'],
    accentColor: 'sky',
  },
  {
    id: 'anthropic',
    name: 'Anthropic Claude',
    vendor: 'Anthropic',
    description:
      'Nuanced writing, deep codebase comprehension, and careful instruction following.',
    status: 'not_connected',
    capabilities: ['Writing', 'Code Review', 'Safety & Precision'],
    accentColor: 'amber',
  },
];

export const MODEL_PLACEHOLDERS: ModelOptionPlaceholder[] = [
  {
    id: 'auto-router',
    label: 'ATLAS Auto Router (Placeholder)',
    providerId: 'auto',
    description: 'Automatic model selection will be enabled in a future phase.',
  },
  {
    id: 'openai-placeholder',
    label: 'OpenAI — Not Connected',
    providerId: 'openai',
    description: 'Provider integration scheduled for a later phase.',
  },
  {
    id: 'gemini-placeholder',
    label: 'Google Gemini — Not Connected',
    providerId: 'gemini',
    description: 'Provider integration scheduled for a later phase.',
  },
  {
    id: 'anthropic-placeholder',
    label: 'Anthropic Claude — Not Connected',
    providerId: 'anthropic',
    description: 'Provider integration scheduled for a later phase.',
  },
];
