import type { AtlasSettings } from '@/types';

export const BACKEND_BASE_URL = 'http://127.0.0.1:4000';

export const APP_META = {
  name: 'ATLAS',
  subtitle: 'Intelligent AI Model Router',
  version: '0.1.0',
  phase: 'Phase 1 — Foundation',
} as const;

export const STORAGE_KEYS = {
  SETTINGS: 'atlas.settings.v1',
  ACTIVE_TAB: 'atlas.navigation.activeTab',
} as const;

export const DEFAULT_SETTINGS: AtlasSettings = {
  autoRoutingEnabled: true,
  selectedModelPlaceholder: 'auto-router',
  theme: 'dark',
  compactMode: false,
  showRoutingHints: true,
  routingStrategyPlaceholder: 'balanced',
};
