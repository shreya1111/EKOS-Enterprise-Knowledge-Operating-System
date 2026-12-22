import { create } from 'zustand';
import { ChatMessage, ChatSession } from '@/services/chatService';

interface ChatState {
  currentSessionId: string | null;
  messages: ChatMessage[];
  sessions: ChatSession[];
  isStreaming: boolean;
  isSending: boolean;
  streamingMessageId: string | null;
  suggestedQuestions: string[];
  error: string | null;
  abortController: AbortController | null;

  setCurrentSession: (sessionId: string | null) => void;
  setMessages: (messages: ChatMessage[]) => void;
  addMessage: (message: ChatMessage) => void;
  updateMessage: (id: string, updates: Partial<ChatMessage>) => void;
  appendToStreamingMessage: (id: string, delta: string) => void;
  removeMessage: (id: string) => void;
  setSessions: (sessions: ChatSession[]) => void;
  setStreaming: (isStreaming: boolean, messageId?: string | null) => void;
  setSending: (isSending: boolean) => void;
  setSuggestedQuestions: (questions: string[]) => void;
  setError: (error: string | null) => void;
  setAbortController: (controller: AbortController | null) => void;
  interruptGeneration: () => void;
  resetConversation: () => void;
}

export const useChatStore = create<ChatState>((set, get) => ({
  currentSessionId: null,
  messages: [],
  sessions: [],
  isStreaming: false,
  isSending: false,
  streamingMessageId: null,
  suggestedQuestions: [],
  error: null,
  abortController: null,

  setCurrentSession: (sessionId) => set({ currentSessionId: sessionId }),

  setMessages: (messages) => set({ messages }),

  addMessage: (message) => set((state) => ({ messages: [...state.messages, message] })),

  updateMessage: (id, updates) =>
    set((state) => ({
      messages: state.messages.map((m) => (m.id === id ? { ...m, ...updates } : m)),
    })),

  appendToStreamingMessage: (id, delta) =>
    set((state) => ({
      messages: state.messages.map((m) =>
        m.id === id ? { ...m, content: m.content + delta } : m
      ),
    })),

  removeMessage: (id) =>
    set((state) => ({ messages: state.messages.filter((m) => m.id !== id) })),

  setSessions: (sessions) => set({ sessions }),

  setStreaming: (isStreaming, messageId = null) =>
    set({ isStreaming, streamingMessageId: isStreaming ? messageId : null }),

  setSending: (isSending) => set({ isSending }),

  setSuggestedQuestions: (suggestedQuestions) => set({ suggestedQuestions }),

  setError: (error) => set({ error }),

  setAbortController: (abortController) => set({ abortController }),

  interruptGeneration: () => {
    const { abortController } = get();
    abortController?.abort();
    set({ isStreaming: false, isSending: false, streamingMessageId: null, abortController: null });
  },

  resetConversation: () =>
    set({
      currentSessionId: null,
      messages: [],
      suggestedQuestions: [],
      error: null,
      isStreaming: false,
      isSending: false,
      streamingMessageId: null,
    }),
}));
