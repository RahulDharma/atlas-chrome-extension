import { Sparkles } from 'lucide-react';
import { cn } from '@/utils/cn';

interface RoutingToggleProps {
  enabled: boolean;
  onToggle: (enabled: boolean) => void;
}

export function RoutingToggle({ enabled, onToggle }: RoutingToggleProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={enabled}
      onClick={() => onToggle(!enabled)}
      title="Automatic routing toggle placeholder (Phase 1)"
      className={cn(
        'inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[11px] font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400',
        enabled
          ? 'border-indigo-500/40 bg-indigo-500/15 text-indigo-200'
          : 'border-slate-700/80 bg-slate-900 text-slate-400 hover:text-slate-200',
      )}
    >
      <Sparkles className="h-3 w-3" aria-hidden="true" />
      <span>Auto Route</span>
      <span
        className={cn(
          'rounded px-1 py-0.2 text-[9px] uppercase tracking-wider',
          enabled ? 'bg-indigo-500/30 text-indigo-100' : 'bg-slate-800 text-slate-500',
        )}
      >
        {enabled ? 'On' : 'Off'}
      </span>
    </button>
  );
}
