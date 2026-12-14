import type { FormEvent, KeyboardEvent } from 'react';
import { SendHorizontal } from 'lucide-react';

interface ChatInputProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  disabled?: boolean;
}

export function ChatInput({
  value,
  onChange,
  onSubmit,
  disabled = false,
}: ChatInputProps) {
  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (disabled) {
      return;
    }
    onSubmit();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      if (!disabled) {
        onSubmit();
      }
    }
  };

  const canSend = !disabled && value.trim().length > 0;

  return (
    <form
      onSubmit={handleFormSubmit}
      className="rounded-xl border border-slate-800 bg-slate-900/90 p-2 focus-within:border-indigo-500/60"
    >
      <label htmlFor="atlas-chat-input" className="sr-only">
        Prompt input
      </label>
      <textarea
        id="atlas-chat-input"
        rows={2}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask ATLAS anything..."
        className="w-full resize-none bg-transparent px-1.5 py-1 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
      />
      <div className="mt-1.5 flex items-center justify-between border-t border-slate-800/80 pt-1.5">
        <span className="text-[10px] text-slate-500">
          Enter to send · Shift+Enter for newline
        </span>
        <button
          type="submit"
          disabled={!canSend}
          aria-label="Send message"
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-500 px-2.5 py-1 text-[11px] font-medium text-white transition-colors hover:bg-indigo-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
        >
          <span>Send</span>
          <SendHorizontal className="h-3 w-3" aria-hidden="true" />
        </button>
      </div>
    </form>
  );
}
