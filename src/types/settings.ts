export type ThemePreference = 'dark' | 'system';

export type RoutingStrategyPlaceholder = 'balanced' | 'cost_optimized' | 'latency_optimized' | 'quality_first';

export interface AtlasSettings {
  autoRoutingEnabled: boolean;
  selectedModelPlaceholder: string;
  theme: ThemePreference;
  compactMode: boolean;
  showRoutingHints: boolean;
  routingStrategyPlaceholder: RoutingStrategyPlaceholder;
}
