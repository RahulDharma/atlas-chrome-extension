import type { LucideIcon } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';

interface MetricPlaceholderCardProps {
  label: string;
  placeholderValue: string;
  helperText: string;
  icon: LucideIcon;
}

export function MetricPlaceholderCard({
  label,
  placeholderValue,
  helperText,
  icon: Icon,
}: MetricPlaceholderCardProps) {
  return (
    <Card className="p-3.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-slate-400">{label}</span>
        <Icon className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
      </div>

      <div className="mt-2 flex items-baseline justify-between gap-2">
        <span className="font-mono text-lg font-semibold tracking-tight text-slate-200">
          {placeholderValue}
        </span>
        <Badge variant="muted" className="text-[10px]">
          Placeholder
        </Badge>
      </div>

      <p className="mt-1.5 text-[11px] leading-snug text-slate-500">{helperText}</p>
    </Card>
  );
}
