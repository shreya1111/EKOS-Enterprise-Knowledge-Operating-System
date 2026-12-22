import React, { useState, KeyboardEvent } from 'react';

interface ChatInputProps {
  onSend: (message: string) => void;
  onInterrupt: () => void;
  isStreaming: boolean;
  isSending: boolean;
  suggestedQuestions: string[];
}

export const ChatInput: React.FC<ChatInputProps> = ({
  onSend,
  onInterrupt,
  isStreaming,
  isSending,
  suggestedQuestions,
}) => {
  const [value, setValue] = useState('');
  const busy = isStreaming || isSending;

  const handleSend = () => {
    const trimmed = value.trim();
    if (!trimmed || busy) return;
    onSend(trimmed);
    setValue('');
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="space-y-2">
      {suggestedQuestions.length > 0 && !busy && (
        <div className="flex flex-wrap gap-2">
          {suggestedQuestions.map((q) => (
            <button
              key={q}
              onClick={() => onSend(q)}
              className="text-xs px-3 py-1.5 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-full transition-colors"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      <div className="flex items-end gap-2 bg-white border border-gray-300 rounded-xl p-2 focus-within:ring-2 focus-within:ring-primary-500">
        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask a question about your organization's knowledge base..."
          rows={1}
          className="flex-1 resize-none border-0 focus:outline-none focus:ring-0 text-sm px-2 py-2 max-h-32"
          disabled={busy}
        />

        {busy ? (
          <button
            onClick={onInterrupt}
            className="flex-shrink-0 flex items-center gap-1.5 px-4 py-2 bg-red-50 text-red-600 rounded-lg text-sm font-medium hover:bg-red-100"
          >
            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
              <rect x="6" y="6" width="12" height="12" rx="1" />
            </svg>
            Stop
          </button>
        ) : (
          <button
            onClick={handleSend}
            disabled={!value.trim()}
            className="flex-shrink-0 flex items-center justify-center w-9 h-9 bg-primary-600 text-white rounded-lg disabled:opacity-40 disabled:cursor-not-allowed hover:bg-primary-700"
            aria-label="Send message"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14 5l7 7m0 0l-7 7m7-7H3" />
            </svg>
          </button>
        )}
      </div>
    </div>
  );
};
