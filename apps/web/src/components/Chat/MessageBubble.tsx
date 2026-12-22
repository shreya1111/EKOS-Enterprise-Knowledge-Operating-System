import React from 'react';
import { ChatMessage, Citation } from '@/services/chatService';
import { renderMessageWithCitations } from './CitationBadge';

interface MessageBubbleProps {
  message: ChatMessage;
  isStreaming: boolean;
  onCitationClick: (citation: Citation) => void;
  onRegenerate: (messageId: string) => void;
  canRegenerate: boolean;
}

export const MessageBubble: React.FC<MessageBubbleProps> = ({
  message,
  isStreaming,
  onCitationClick,
  onRegenerate,
  canRegenerate,
}) => {
  const isUser = message.role === 'user';

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[80%] ${isUser ? 'order-2' : 'order-1'}`}>
        <div
          className={`
            rounded-2xl px-4 py-3 text-sm leading-relaxed
            ${isUser ? 'bg-primary-600 text-white' : 'bg-white border border-gray-200 text-gray-800'}
          `}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="whitespace-pre-wrap">
              {renderMessageWithCitations(message.content, message.citations, onCitationClick)}
              {isStreaming && <span className="inline-block w-1.5 h-4 bg-gray-400 ml-0.5 animate-pulse" />}
            </div>
          )}
        </div>

        {!isUser && !isStreaming && (
          <div className="flex items-center gap-3 mt-1.5 px-1">
            {message.provider_used && (
              <span className="text-xs text-gray-400">
                {message.provider_used}
                {message.model_used ? ` · ${message.model_used}` : ''}
              </span>
            )}
            {canRegenerate && (
              <button
                onClick={() => onRegenerate(message.id)}
                className="text-xs text-gray-500 hover:text-primary-600 flex items-center gap-1"
              >
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                </svg>
                Regenerate
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
