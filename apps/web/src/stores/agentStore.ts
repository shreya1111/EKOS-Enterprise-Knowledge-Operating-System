import { create } from 'zustand';
import { AgentMessage, AgentSession, ExecutionTraceEntry, ToolCall } from '@/services/agentService';

interface AgentState {
  currentSessionId: string | null;
  messages: AgentMessage[];
  sessions: AgentSession[];
  isSending: boolean;
  error: string | null;

  // Live view of the most recent run (Agent Activity Panel / Execution Timeline / Tool Call Viewer)
  activeExecutionTrace: ExecutionTraceEntry[];
  activeToolCalls: ToolCall[];
  activeAgentOutputs: Record<string, string>;

  setCurrentSession: (sessionId: string | null) => void;
  setMessages: (messages: AgentMessage[]) => void;
  addMessage: (message: AgentMessage) => void;
  setSessions: (sessions: AgentSession[]) => void;
  setSending: (sending: boolean) => void;
  setError: (error: string | null) => void;
  setActiveRun: (trace: ExecutionTraceEntry[], toolCalls: ToolCall[], agentOutputs: Record<string, string>) => void;
  resetConversation: () => void;
}

export const useAgentStore = create<AgentState>((set) => ({
  currentSessionId: null,
  messages: [],
  sessions: [],
  isSending: false,
  error: null,
  activeExecutionTrace: [],
  activeToolCalls: [],
  activeAgentOutputs: {},

  setCurrentSession: (sessionId) => set({ currentSessionId: sessionId }),
  setMessages: (messages) => set({ messages }),
  addMessage: (message) => set((state) => ({ messages: [...state.messages, message] })),
  setSessions: (sessions) => set({ sessions }),
  setSending: (isSending) => set({ isSending }),
  setError: (error) => set({ error }),

  setActiveRun: (activeExecutionTrace, activeToolCalls, activeAgentOutputs) =>
    set({ activeExecutionTrace, activeToolCalls, activeAgentOutputs }),

  resetConversation: () =>
    set({
      currentSessionId: null, messages: [], error: null,
      activeExecutionTrace: [], activeToolCalls: [], activeAgentOutputs: {},
    }),
}));
