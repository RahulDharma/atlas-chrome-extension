import { Palette, RotateCcw, Sliders, Route } from 'lucide-react';
import { ProviderCard } from '@/components/ProviderCard';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { ToggleSwitch } from '@/components/ui/ToggleSwitch';
import { PROVIDERS } from '@/configuration/providers';
import type {
  AtlasSettings,
  RoutingStrategyPlaceholder,
  ThemePreference,
} from '@/types';

interface SettingsPageProps {
  settings: AtlasSettings;
  onUpdateSettings: (patch: Partial<AtlasSettings>) => void;
  onResetSettings: () => void;
}

const ROUTING_STRATEGIES: Array<{
  value: RoutingStrategyPlaceholder;
  label: string;
}> = [
  { value: 'balanced', label: 'Balanced (Placeholder)' },
  { value: 'cost_optimized', label: 'Cost Optimized (Placeholder)' },
  { value: 'latency_optimized', label: 'Latency Optimized (Placeholder)' },
  { value: 'quality_first', label: 'Quality First (Placeholder)' },
];

export function SettingsPage({
  settings,
  onUpdateSettings,
  onResetSettings,
}: SettingsPageProps) {
  return (
    <div className="flex flex-col gap-4 pb-2">
      {/* General Settings */}
      <section aria-labelledby="general-settings-heading" className="space-y-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Sliders className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <h2
              id="general-settings-heading"
              className="text-xs font-semibold uppercase tracking-wider text-slate-300"
            >
              General Settings
            </h2>
          </div>
          <button
            type="button"
            onClick={onResetSettings}
            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-slate-400 transition-colors hover:bg-slate-800 hover:text-slate-200"
          >
            <RotateCcw className="h-3 w-3" aria-hidden="true" />
            Reset
          </button>
        </div>

        <Card className="space-y-3 p-3.5">
          <ToggleSwitch
            id="setting-compact-mode"
            label="Compact workspace layout"
            description="Reduce vertical padding in conversation and dashboard panels."
            checked={settings.compactMode}
            onChange={(compactMode) => onUpdateSettings({ compactMode })}
          />
          <div className="border-t border-slate-800/80 pt-3">
            <ToggleSwitch
              id="setting-routing-hints"
              label="Show routing hints"
              description="Display model routing placeholders alongside assistant messages."
              checked={settings.showRoutingHints}
              onChange={(showRoutingHints) =>
                onUpdateSettings({ showRoutingHints })
              }
            />
          </div>
        </Card>
      </section>

      {/* Routing Preferences Placeholder */}
      <section aria-labelledby="routing-prefs-heading" className="space-y-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <Route className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <h2
              id="routing-prefs-heading"
              className="text-xs font-semibold uppercase tracking-wider text-slate-300"
            >
              Routing Preferences
            </h2>
          </div>
          <Badge variant="muted" className="text-[10px]">
            Placeholder
          </Badge>
        </div>

        <Card className="space-y-3 p-3.5">
          <ToggleSwitch
            id="setting-auto-routing"
            label="Automatic model routing"
            description="Placeholder toggle for intelligent prompt-based model selection."
            checked={settings.autoRoutingEnabled}
            onChange={(autoRoutingEnabled) =>
              onUpdateSettings({ autoRoutingEnabled })
            }
          />

          <div className="border-t border-slate-800/80 pt-3">
            <label
              htmlFor="routing-strategy-select"
              className="block text-xs font-medium text-slate-200"
            >
              Default Routing Strategy
            </label>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Active routing rules will be enabled in a future phase.
            </p>
            <select
              id="routing-strategy-select"
              value={settings.routingStrategyPlaceholder}
              onChange={(e) =>
                onUpdateSettings({
                  routingStrategyPlaceholder: e.target
                    .value as RoutingStrategyPlaceholder,
                })
              }
              className="mt-2 w-full rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              {ROUTING_STRATEGIES.map((strategy) => (
                <option key={strategy.value} value={strategy.value}>
                  {strategy.label}
                </option>
              ))}
            </select>
          </div>
        </Card>
      </section>

      {/* Theme Settings */}
      <section aria-labelledby="theme-settings-heading" className="space-y-2">
        <div className="flex items-center gap-1.5">
          <Palette className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
          <h2
            id="theme-settings-heading"
            className="text-xs font-semibold uppercase tracking-wider text-slate-300"
          >
            Theme Settings
          </h2>
        </div>

        <Card className="p-3.5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <p className="text-xs font-medium text-slate-200">Interface Theme</p>
              <p className="text-[11px] text-slate-400">
                Dark developer aesthetic is active by default.
              </p>
            </div>
            <select
              aria-label="Interface Theme"
              value={settings.theme}
              onChange={(e) =>
                onUpdateSettings({ theme: e.target.value as ThemePreference })
              }
              className="rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
            >
              <option value="dark">Dark (Default)</option>
              <option value="system">System (Dark Fallback)</option>
            </select>
          </div>
        </Card>
      </section>

      {/* Provider Configuration Cards */}
      <section aria-labelledby="providers-heading" className="space-y-2">
        <div className="flex items-center justify-between">
          <h2
            id="providers-heading"
            className="text-xs font-semibold uppercase tracking-wider text-slate-300"
          >
            AI Providers
          </h2>
          <Badge variant="muted" className="text-[10px]">
            0 / {PROVIDERS.length} Connected
          </Badge>
        </div>

        <div className="flex flex-col gap-2.5">
          {PROVIDERS.map((provider) => (
            <ProviderCard key={provider.id} provider={provider} />
          ))}
        </div>
      </section>
    </div>
  );
}
