import React from 'react';
import { ChatSession } from '@/services/chatService';

interface ConversationHistorySidebarProps {
  sessions: ChatSession[];
  currentSessionId: string | null;
  onSelectSession: (sessionId: string) => void;
  onNewChat: () => void;
  onDeleteSession: (sessionId: string) => void;
  isLoading: boolean;
}

export const ConversationHistorySidebar: React.FC<ConversationHistorySidebarProps> = ({
  sessions,
  currentSessionId,
  onSelectSession,
  onNewChat,
  onDeleteSession,
  isLoading,
}) => {
  const formatDate = (date: string) => {
    return new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

  return (
    <aside className="w-full lg:w-64 flex-shrink-0 bg-white rounded-lg border border-gray-200 flex flex-col max-h-[calc(100vh-200px)]">
      <div className="p-3 border-b border-gray-200">
        <button
          onClick={onNewChat}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-primary-600 text-white rounded-lg text-sm font-medium hover:bg-primary-700"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          New Chat
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {isLoading ? (
          <p className="text-xs text-gray-400 text-center py-4">Loading...</p>
        ) : sessions.length === 0 ? (
          <p className="text-xs text-gray-400 text-center py-4">No conversations yet</p>
        ) : (
          sessions.map((session) => (
            <div
              key={session.id}
              className={`
                group flex items-center justify-between rounded-lg px-3 py-2 cursor-pointer text-sm
                ${session.id === currentSessionId ? 'bg-primary-50 text-primary-700' : 'hover:bg-gray-50 text-gray-700'}
              `}
              onClick={() => onSelectSession(session.id)}
            >
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{session.title || 'New conversation'}</p>
                <p className="text-xs text-gray-400">{formatDate(session.updated_at)}</p>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteSession(session.id);
                }}
                className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-red-600 flex-shrink-0 ml-2"
                aria-label="Delete conversation"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>
            </div>
          ))
        )}
      </div>
    </aside>
  );
};
