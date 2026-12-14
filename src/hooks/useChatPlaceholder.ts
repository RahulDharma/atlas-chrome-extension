import { useCallback, useState } from 'react';
import { createMessageId } from '@/utils/format';
import type { ChatMessage } from '@/types';

/**
 * Local-only Phase 1 chat state.
 * Does not call any AI provider API or perform model routing.
 */
export function useChatPlaceholder() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState('');

  const sendPlaceholderMessage = useCallback(
    (content: string, modelLabel: string, autoRoutingEnabled: boolean) => {
      const trimmed = content.trim();
      if (!trimmed) {
        return;
      }

      const now = new Date().toISOString();
      const userMessage: ChatMessage = {
        id: createMessageId(),
        role: 'user',
        content: trimmed,
        timestamp: now,
      };

      const assistantNotice: ChatMessage = {
        id: createMessageId(),
        role: 'assistant',
        content:
          'Phase 1 Foundation: AI provider integrations and intelligent model routing are not connected yet. Your prompt was captured locally in the interface.',
        timestamp: now,
        modelLabel: autoRoutingEnabled ? 'Auto Router (Placeholder)' : modelLabel,
        isPlaceholder: true,
      };

      setMessages((prev) => [...prev, userMessage, assistantNotice]);
      setDraft('');
    },
    [],
  );

  const clearMessages = useCallback(() => {
    setMessages([]);
  }, []);

  return {
    messages,
    draft,
    setDraft,
    sendPlaceholderMessage,
    clearMessages,
  };
}
