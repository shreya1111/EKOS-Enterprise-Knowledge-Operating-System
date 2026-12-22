import { create } from 'zustand';
import { persist } from 'zustand/middleware';

/**
 * Persists the user's last active chat session id across page reloads, so
 * returning to /chat resumes the previous conversation instead of always
 * starting a fresh session. Distinct from `chatStore`, which holds the
 * ephemeral in-memory message list and streaming state for the active tab.
 */
interface SessionState {
  lastActiveSessionId: string | null;
  setLastActiveSessionId: (sessionId: string | null) => void;
}

export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      lastActiveSessionId: null,
      setLastActiveSessionId: (sessionId) => set({ lastActiveSessionId: sessionId }),
    }),
    { name: 'ekos-chat-session' }
  )
);
