import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Layout } from '@/components/Layout/Layout';
import { ConversationHistorySidebar } from '@/components/Chat/ConversationHistorySidebar';
import { MessageBubble } from '@/components/Chat/MessageBubble';
import { ChatInput } from '@/components/Chat/ChatInput';
import { SourceViewerPanel } from '@/components/Chat/SourceViewerPanel';
import { useChatStore } from '@/stores/chatStore';
import { useSessionStore } from '@/stores/sessionStore';
import { useSettingsStore } from '@/stores/settingsStore';
import { chatService, ChatMessage, Citation } from '@/services/chatService';

const RETRY_LIMIT = 2;
const STREAM_TIMEOUT_MS = 45000;

export const ChatPage: React.FC = () => {
  const {
    currentSessionId,
    messages,
    sessions,
    isStreaming,
    isSending,
    suggestedQuestions,
    error,
    setCurrentSession,
    setMessages,
    addMessage,
    updateMessage,
    appendToStreamingMessage,
    setSessions,
    setStreaming,
    setSending,
    setSuggestedQuestions,
    setError,
    setAbortController,
    interruptGeneration,
    resetConversation,
  } = useChatStore();

  const { lastActiveSessionId, setLastActiveSessionId } = useSessionStore();
  const { provider, model } = useSettingsStore();

  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const loadSessions = useCallback(async () => {
    setSessionsLoading(true);
    try {
      const response = await chatService.listSessions();
      setSessions(response.sessions);
    } catch {
      // Non-fatal: history sidebar just stays empty.
    } finally {
      setSessionsLoading(false);
    }
  }, [setSessions]);

  const loadHistory = useCallback(
    async (sessionId: string) => {
      try {
        const history = await chatService.getHistory(sessionId);
        setMessages(history.messages);
        setCurrentSession(sessionId);
        setLastActiveSessionId(sessionId);
      } catch {
        // Session may have been deleted elsewhere; fall back to a fresh chat.
        resetConversation();
        setLastActiveSessionId(null);
      }
    },
    [setMessages, setCurrentSession, setLastActiveSessionId, resetConversation]
  );

  useEffect(() => {
    loadSessions();
    if (lastActiveSessionId) {
      loadHistory(lastActiveSessionId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  const sendWithRetry = useCallback(
    async (message: string, attempt = 0) => {
      const controller = new AbortController();
      setAbortController(controller);

      const userMessage: ChatMessage = {
        id: `temp-user-${Date.now()}`,
        session_id: currentSessionId || '',
        role: 'user',
        content: message,
        created_at: new Date().toISOString(),
      };
      addMessage(userMessage);

      const assistantMessageId = `temp-assistant-${Date.now()}`;
      const assistantMessage: ChatMessage = {
        id: assistantMessageId,
        session_id: currentSessionId || '',
        role: 'assistant',
        content: '',
        created_at: new Date().toISOString(),
      };
      addMessage(assistantMessage);

      setStreaming(true, assistantMessageId);
      setError(null);
      setSuggestedQuestions([]);

      const timeoutHandle = setTimeout(() => controller.abort(), STREAM_TIMEOUT_MS);

      let resolvedSessionId = currentSessionId;
      let receivedAnyToken = false;

      try {
        await chatService.streamMessage(
          {
            message,
            session_id: currentSessionId || undefined,
            provider: provider || undefined,
            model: model || undefined,
          },
          (event) => {
            switch (event.type) {
              case 'start':
                resolvedSessionId = event.data.session_id;
                break;
              case 'token':
                receivedAnyToken = true;
                appendToStreamingMessage(assistantMessageId, event.data.delta);
                break;
              case 'citations':
                updateMessage(assistantMessageId, { citations: event.data.citations });
                break;
              case 'suggested_questions':
                setSuggestedQuestions(event.data.questions);
                break;
              case 'error':
                setError(event.data.message);
                break;
              case 'done':
                updateMessage(assistantMessageId, { id: event.data.message_id });
                if (event.data.session_id) {
                  resolvedSessionId = event.data.session_id;
                }
                break;
            }
          },
          controller.signal
        );

        if (resolvedSessionId && resolvedSessionId !== currentSessionId) {
          setCurrentSession(resolvedSessionId);
          setLastActiveSessionId(resolvedSessionId);
          loadSessions();
        }
      } catch (err: any) {
        const aborted = err?.name === 'AbortError';

        if (aborted) {
          // User-initiated interrupt; keep whatever content streamed so far.
          if (!receivedAnyToken) {
            updateMessage(assistantMessageId, { content: 'Generation stopped.' });
          }
        } else if (attempt < RETRY_LIMIT) {
          // Transient network/timeout failure: retry with backoff, replacing
          // the failed assistant bubble rather than duplicating turns.
          updateMessage(assistantMessageId, { content: '' });
          setTimeout(() => sendWithRetry(message, attempt + 1), 1000 * (attempt + 1));
          clearTimeout(timeoutHandle);
          return;
        } else {
          updateMessage(assistantMessageId, {
            content: "I'm sorry, something went wrong generating a response. Please try again.",
          });
          setError(err?.message || 'Chat request failed');
        }
      } finally {
        clearTimeout(timeoutHandle);
        setStreaming(false);
        setAbortController(null);
      }
    },
    [
      currentSessionId,
      provider,
      model,
      addMessage,
      updateMessage,
      appendToStreamingMessage,
      setStreaming,
      setError,
      setSuggestedQuestions,
      setCurrentSession,
      setLastActiveSessionId,
      setAbortController,
      loadSessions,
    ]
  );

  const handleSend = (message: string) => {
    sendWithRetry(message, 0);
  };

  const handleRegenerate = async (messageId: string) => {
    if (!currentSessionId) return;

    setSending(true);
    setError(null);

    try {
      const response = await chatService.sendMessage({
        message: '', // ignored server-side when regenerate_message_id is set
        session_id: currentSessionId,
        regenerate_message_id: messageId,
        provider: provider || undefined,
        model: model || undefined,
      });
      updateMessage(messageId, response.message);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to regenerate response');
    } finally {
      setSending(false);
    }
  };

  const handleNewChat = () => {
    resetConversation();
    setLastActiveSessionId(null);
  };

  const handleDeleteSession = async (sessionId: string) => {
    try {
      await chatService.deleteHistory(sessionId);
      setSessions(sessions.filter((s) => s.id !== sessionId));
      if (sessionId === currentSessionId) {
        handleNewChat();
      }
    } catch {
      setError('Failed to delete conversation');
    }
  };

  const lastAssistantMessageId = [...messages].reverse().find((m) => m.role === 'assistant')?.id;

  return (
    <Layout>
      <div className="flex flex-col lg:flex-row gap-4 h-[calc(100vh-140px)]">
        <ConversationHistorySidebar
          sessions={sessions}
          currentSessionId={currentSessionId}
          onSelectSession={loadHistory}
          onNewChat={handleNewChat}
          onDeleteSession={handleDeleteSession}
          isLoading={sessionsLoading}
        />

        <div className="flex-1 flex flex-col bg-white rounded-lg border border-gray-200 overflow-hidden">
          <div className="px-4 py-3 border-b border-gray-200">
            <h1 className="font-semibold text-gray-900">AI Assistant</h1>
            <p className="text-xs text-gray-500">
              Ask questions about your organization&apos;s documents. Answers are grounded in your knowledge base with citations.
            </p>
          </div>

          <div ref={scrollRef} className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center text-gray-500 px-8">
                <svg className="w-12 h-12 text-gray-300 mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-3l-3 3v-3z" />
                </svg>
                <p>Start a conversation with your knowledge base assistant.</p>
              </div>
            )}

            {messages.map((message) => (
              <MessageBubble
                key={message.id}
                message={message}
                isStreaming={isStreaming && message.role === 'assistant' && message.id === lastAssistantMessageId}
                onCitationClick={setActiveCitation}
                onRegenerate={handleRegenerate}
                canRegenerate={message.id === lastAssistantMessageId && !isStreaming && !isSending}
              />
            ))}
          </div>

          {error && (
            <div className="mx-4 mb-2 px-3 py-2 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700">
              {error}
            </div>
          )}

          <div className="p-4 border-t border-gray-200">
            <ChatInput
              onSend={handleSend}
              onInterrupt={interruptGeneration}
              isStreaming={isStreaming}
              isSending={isSending}
              suggestedQuestions={suggestedQuestions}
            />
          </div>
        </div>
      </div>

      <SourceViewerPanel citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </Layout>
  );
};
