import type { ReactNode } from 'react';
import { cn } from '@/utils/cn';

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className }: CardProps) {
  return (
    <div
      className={cn(
        'rounded-xl border border-slate-800/90 bg-slate-900/70 shadow-sm backdrop-blur-sm',
        className,
      )}
    >
      {children}
    </div>
  );
}
