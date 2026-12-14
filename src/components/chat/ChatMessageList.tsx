import { Bot, User } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { formatTimestamp } from '@/utils/format';
import { cn } from '@/utils/cn';
import type { ChatMessage } from '@/types';

interface ChatMessageListProps {
  messages: ChatMessage[];
}

export function ChatMessageList({ messages }: ChatMessageListProps) {
  return (
    <div className="flex flex-col gap-3 py-2" role="log" aria-label="Conversation history">
      {messages.map((msg) => {
        const isUser = msg.role === 'user';
        return (
          <div
            key={msg.id}
            className={cn('flex items-start gap-2.5', isUser ? 'flex-row-reverse' : 'flex-row')}
          >
            <div
              className={cn(
                'flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border',
                isUser
                  ? 'border-indigo-500/40 bg-indigo-500/20 text-indigo-200'
                  : 'border-slate-700/80 bg-slate-800/90 text-slate-300',
              )}
            >
              {isUser ? (
                <User className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Bot className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </div>

            <div
              className={cn(
                'max-w-[82%] rounded-xl border px-3 py-2 text-xs leading-relaxed',
                isUser
                  ? 'border-indigo-500/30 bg-indigo-500/15 text-slate-100'
                  : 'border-slate-800 bg-slate-900/90 text-slate-300',
              )}
            >
              <p className="whitespace-pre-wrap break-words">{msg.content}</p>

              <div className="mt-1.5 flex items-center justify-between gap-2 text-[10px] text-slate-500">
                <span>{formatTimestamp(msg.timestamp)}</span>
                {msg.modelLabel ? (
                  <Badge variant="muted" className="px-1.5 py-0 text-[9px]">
                    {msg.modelLabel}
                  </Badge>
                ) : null}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
