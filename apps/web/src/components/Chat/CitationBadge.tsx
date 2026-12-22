import React from 'react';
import { Citation } from '@/services/chatService';

interface CitationBadgeProps {
  citation: Citation;
  onClick: (citation: Citation) => void;
}

export const CitationBadge: React.FC<CitationBadgeProps> = ({ citation, onClick }) => {
  return (
    <button
      onClick={() => onClick(citation)}
      className="inline-flex items-center justify-center w-5 h-5 text-[10px] font-semibold rounded-full bg-primary-100 text-primary-700 hover:bg-primary-200 align-super mx-0.5"
      title={citation.document_title || citation.document_filename}
    >
      {citation.citation_index}
    </button>
  );
};

/**
 * Renders assistant message content, converting inline `[n]` reference
 * markers into clickable CitationBadge components that open the source
 * viewer panel.
 */
export const renderMessageWithCitations = (
  content: string,
  citations: Citation[] | undefined,
  onCitationClick: (citation: Citation) => void
): React.ReactNode => {
  if (!citations || citations.length === 0) {
    return content;
  }

  const citationByIndex = new Map(citations.map((c) => [c.citation_index, c]));
  const parts = content.split(/\[(\d+)\]/g);

  return parts.map((part, idx) => {
    if (idx % 2 === 1) {
      const citation = citationByIndex.get(Number(part));
      if (citation) {
        return <CitationBadge key={idx} citation={citation} onClick={onCitationClick} />;
      }
      return `[${part}]`;
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
};
