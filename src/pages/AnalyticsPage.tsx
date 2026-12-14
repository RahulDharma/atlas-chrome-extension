import {
  Activity,
  Clock,
  Coins,
  Cpu,
  GitCompare,
  Info,
} from 'lucide-react';
import { MetricPlaceholderCard } from '@/components/analytics/MetricPlaceholderCard';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { PROVIDERS } from '@/configuration/providers';

export function AnalyticsPage() {
  return (
    <div className="flex flex-col gap-3">
      <Card className="border-indigo-500/25 bg-indigo-500/5 p-3">
        <div className="flex items-start gap-2.5">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-indigo-300" aria-hidden="true" />
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xs font-semibold text-slate-100">
                Analytics Dashboard Placeholder
              </h2>
              <Badge variant="accent" className="text-[10px]">
                Phase 1
              </Badge>
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
              All metrics below are structural placeholders. No telemetry is collected and no fabricated usage data is shown.
            </p>
          </div>
        </div>
      </Card>

      {/* Primary KPIs */}
      <div className="grid grid-cols-2 gap-2.5">
        <MetricPlaceholderCard
          label="Total Requests"
          placeholderValue="—"
          helperText="Awaiting Phase 2 routing"
          icon={Activity}
        />
        <MetricPlaceholderCard
          label="Estimated API Cost"
          placeholderValue="—"
          helperText="No provider billing connected"
          icon={Coins}
        />
        <MetricPlaceholderCard
          label="Average Latency"
          placeholderValue="—"
          helperText="Measured per routed request"
          icon={Clock}
        />
        <MetricPlaceholderCard
          label="Model Usage"
          placeholderValue="—"
          helperText="Distribution across models"
          icon={Cpu}
        />
      </div>

      {/* Provider Comparison Placeholder */}
      <Card className="p-3.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-slate-400" aria-hidden="true" />
            <h3 className="text-xs font-semibold text-slate-200">
              Provider Comparison
            </h3>
          </div>
          <Badge variant="muted" className="text-[10px]">
            Placeholder
          </Badge>
        </div>

        <p className="mt-1 text-[11px] text-slate-400">
          Side-by-side latency, cost, and request share will populate once providers are connected.
        </p>

        <div className="mt-3 divide-y divide-slate-800/80 rounded-lg border border-slate-800/80 bg-slate-950/60">
          {PROVIDERS.map((provider) => (
            <div
              key={provider.id}
              className="flex items-center justify-between px-3 py-2 text-xs"
            >
              <div>
                <p className="font-medium text-slate-200">{provider.name}</p>
                <p className="text-[10px] text-slate-500">Not Connected</p>
              </div>
              <div className="flex items-center gap-3 font-mono text-[11px] text-slate-500">
                <span>Req: —</span>
                <span>Avg: —</span>
                <span>Cost: —</span>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
