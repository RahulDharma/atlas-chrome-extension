import type { ReactNode } from 'react';
import { cn } from '@/utils/cn';

type BadgeVariant = 'neutral' | 'accent' | 'warning' | 'muted';

interface BadgeProps {
  children: ReactNode;
  variant?: BadgeVariant;
  className?: string;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  neutral: 'border-slate-700/80 bg-slate-800/80 text-slate-300',
  accent: 'border-indigo-500/40 bg-indigo-500/15 text-indigo-300',
  warning: 'border-amber-500/35 bg-amber-500/10 text-amber-300',
  muted: 'border-slate-800 bg-slate-900/80 text-slate-400',
};

export function Badge({ children, variant = 'neutral', className }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium tracking-tight',
        VARIANT_CLASSES[variant],
        className,
      )}
    >
      {children}
    </span>
  );
}
