import { useCallback, useRef, useState } from 'react';
import { apiClient, ApiClientError } from '@/services/apiClient';
import { createMessageId } from '@/utils/format';
import type { ChatMessage } from '@/types';

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inFlightRef = useRef(false);

  const sendChatMessage = useCallback(async (content: string) => {
    const trimmed = content.trim();
    if (!trimmed || inFlightRef.current) {
      return;
    }

    inFlightRef.current = true;
    setIsLoading(true);
    setError(null);
    setDraft('');

    const userMessage: ChatMessage = {
      id: createMessageId(),
      role: 'user',
      content: trimmed,
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMessage]);

    try {
      const result = await apiClient.sendChatMessage(trimmed);
      const assistantMessage: ChatMessage = {
        id: createMessageId(),
        role: 'assistant',
        content: result.response,
        timestamp: new Date().toISOString(),
        modelLabel: `${result.provider} · ${result.model}`,
      };
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err) {
      const message =
        err instanceof ApiClientError
          ? err.message
          : 'Failed to communicate with the ATLAS backend.';
      setError(message);
    } finally {
      inFlightRef.current = false;
      setIsLoading(false);
    }
  }, []);

  const clearMessages = useCallback(() => {
    setMessages([]);
    setError(null);
  }, []);

  return {
    messages,
    draft,
    setDraft,
    isLoading,
    error,
    sendChatMessage,
    clearMessages,
  };
}
