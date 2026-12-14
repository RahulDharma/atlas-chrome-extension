import { Cpu, CircleOff } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import type { ProviderInfo } from '@/types';

interface ProviderCardProps {
  provider: ProviderInfo;
}

export function ProviderCard({ provider }: ProviderCardProps) {
  return (
    <Card className="p-3.5 transition-colors hover:border-slate-700">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-slate-700/80 bg-slate-800/80 text-slate-300">
            <Cpu className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h3 className="text-xs font-semibold text-slate-100">{provider.name}</h3>
            <p className="text-[11px] text-slate-400">{provider.vendor}</p>
          </div>
        </div>

        <Badge variant="muted" className="shrink-0">
          <CircleOff className="h-3 w-3 text-slate-500" aria-hidden="true" />
          Not Connected
        </Badge>
      </div>

      <p className="mt-2.5 text-xs leading-relaxed text-slate-400">
        {provider.description}
      </p>

      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        {provider.capabilities.map((capability) => (
          <span
            key={capability}
            className="rounded-md border border-slate-800 bg-slate-950/70 px-1.5 py-0.5 text-[10px] font-medium text-slate-400"
          >
            {capability}
          </span>
        ))}
      </div>

      <p className="mt-2.5 border-t border-slate-800/80 pt-2 text-[11px] text-slate-500">
        Provider authentication and API keys will be configured in a future release.
      </p>
    </Card>
  );
}
