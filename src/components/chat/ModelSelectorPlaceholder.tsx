import { Layers } from 'lucide-react';
import { MODEL_PLACEHOLDERS } from '@/configuration/providers';

interface ModelSelectorPlaceholderProps {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}

export function ModelSelectorPlaceholder({
  value,
  onChange,
  disabled = false,
}: ModelSelectorPlaceholderProps) {
  return (
    <div className="flex items-center gap-1.5">
      <Layers className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
      <label htmlFor="model-selector" className="sr-only">
        Model selection placeholder
      </label>
      <select
        id="model-selector"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        className="w-full max-w-[210px] truncate rounded-lg border border-slate-700/80 bg-slate-900 px-2 py-1 text-[11px] font-medium text-slate-200 focus:border-indigo-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
      >
        {MODEL_PLACEHOLDERS.map((option) => (
          <option key={option.id} value={option.id}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
