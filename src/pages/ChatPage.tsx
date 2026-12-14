import { useEffect, useState } from 'react';
import { AlertCircle, Loader2, Trash2 } from 'lucide-react';
import { ChatEmptyState } from '@/components/chat/ChatEmptyState';
import { ChatInput } from '@/components/chat/ChatInput';
import { ChatMessageList } from '@/components/chat/ChatMessageList';
import { ModelSelectorPlaceholder } from '@/components/chat/ModelSelectorPlaceholder';
import { RoutingToggle } from '@/components/chat/RoutingToggle';
import { useChat } from '@/hooks/useChat';
import { apiClient } from '@/services/apiClient';
import { cn } from '@/utils/cn';
import type { AtlasSettings } from '@/types';

interface ChatPageProps {
  settings: AtlasSettings;
  onUpdateSettings: (patch: Partial<AtlasSettings>) => void;
}

type BackendStatus = 'checking' | 'online' | 'offline';

export function ChatPage({ settings, onUpdateSettings }: ChatPageProps) {
  const {
    messages,
    draft,
    setDraft,
    isLoading,
    error,
    sendChatMessage,
    clearMessages,
  } = useChat();
  const [backendStatus, setBackendStatus] = useState<BackendStatus>('checking');

  useEffect(() => {
    let mounted = true;
    void apiClient
      .checkHealth()
      .then(() => {
        if (mounted) {
          setBackendStatus('online');
        }
      })
      .catch(() => {
        if (mounted) {
          setBackendStatus('offline');
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  const handleSend = () => {
    void sendChatMessage(draft);
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/80 bg-slate-900/60 px-2.5 py-2">
        <ModelSelectorPlaceholder
          value={settings.selectedModelPlaceholder}
          onChange={(selectedModelPlaceholder) =>
            onUpdateSettings({ selectedModelPlaceholder })
          }
          disabled={settings.autoRoutingEnabled}
        />

        <div className="flex items-center gap-1.5">
          <span
            title={`Backend status: ${backendStatus}`}
            aria-label={`Backend status: ${backendStatus}`}
            className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-950/70 px-1.5 py-0.5 text-[10px] font-medium text-slate-400"
          >
            <span
              className={cn(
                'h-1.5 w-1.5 rounded-full',
                backendStatus === 'online' && 'bg-emerald-400',
                backendStatus === 'offline' && 'bg-rose-400',
                backendStatus === 'checking' && 'bg-amber-400',
              )}
            />
            <span className="capitalize">{backendStatus}</span>
          </span>

          <RoutingToggle
            enabled={settings.autoRoutingEnabled}
            onToggle={(autoRoutingEnabled) =>
              onUpdateSettings({ autoRoutingEnabled })
            }
          />
          {messages.length > 0 ? (
            <button
              type="button"
              onClick={clearMessages}
              title="Clear local messages"
              aria-label="Clear local messages"
              className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 transition-colors hover:border-slate-700 hover:text-slate-200"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          ) : null}
        </div>
      </div>

      {/* Conversation Display */}
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto rounded-xl border border-slate-800/70 bg-slate-900/30 px-3">
        {messages.length === 0 ? (
          <ChatEmptyState />
        ) : (
          <ChatMessageList messages={messages} />
        )}

        {isLoading ? (
          <div
            role="status"
            aria-live="polite"
            className="mb-2 flex items-center gap-2 self-start rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-[11px] text-slate-400"
          >
            <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-400" aria-hidden="true" />
            <span>Waiting for Gemini response...</span>
          </div>
        ) : null}
      </div>

      {/* Error Banner */}
      {error ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-2 text-[11px] text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* Message Input */}
      <div className="shrink-0">
        <ChatInput
          value={draft}
          onChange={setDraft}
          onSubmit={handleSend}
          disabled={isLoading}
        />
      </div>
    </div>
  );
}
