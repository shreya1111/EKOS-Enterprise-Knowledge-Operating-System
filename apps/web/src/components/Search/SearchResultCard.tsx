import React from 'react';
import { SearchResultItem } from '@/services/searchService';

interface SearchResultCardProps {
  result: SearchResultItem;
  onPreview: (result: SearchResultItem) => void;
}

/** Wraps `**term**` markdown-style highlight markers (from the backend's
 * citation highlighting convention) in a styled <mark> tag. */
function renderHighlighted(text: string): React.ReactNode {
  const parts = text.split(/\*\*(.+?)\*\*/g);
  return parts.map((part, idx) =>
    idx % 2 === 1 ? (
      <mark key={idx} className="bg-yellow-200 text-gray-900 rounded px-0.5">
        {part}
      </mark>
    ) : (
      <React.Fragment key={idx}>{part}</React.Fragment>
    )
  );
}

export const SearchResultCard: React.FC<SearchResultCardProps> = ({ result, onPreview }) => {
  const scoreLabel = result.rerank_score ?? result.hybrid_score ?? result.final_score;

  return (
    <div className="bg-white rounded-lg border border-gray-200 p-4 hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <button
            onClick={() => onPreview(result)}
            className="text-left font-medium text-primary-700 hover:text-primary-900 hover:underline truncate block"
          >
            {result.document_title || result.document_filename || result.document_id}
          </button>

          <div className="flex items-center gap-2 mt-1 text-xs text-gray-500">
            {result.document_type && (
              <span className="uppercase font-medium">{result.document_type}</span>
            )}
            {result.page_number && <span>Page {result.page_number}</span>}
            {result.section && <span>{result.section}</span>}
            {result.department && (
              <span className="bg-gray-100 text-gray-700 px-1.5 py-0.5 rounded">{result.department}</span>
            )}
          </div>

          <p className="text-sm text-gray-700 mt-2 line-clamp-3">
            {renderHighlighted(result.highlighted_text || result.chunk_text)}
          </p>
        </div>

        <div className="flex flex-col items-end gap-1 flex-shrink-0">
          <span
            className="text-xs font-semibold text-primary-700 bg-primary-50 px-2 py-1 rounded-full"
            title="Relevance score"
          >
            {(scoreLabel * 100).toFixed(0)}%
          </span>
          {result.document_link && (
            <a
              href={result.document_link}
              target="_blank"
              rel="noreferrer"
              className="text-xs text-gray-500 hover:text-primary-600"
            >
              Open document →
            </a>
          )}
        </div>
      </div>
    </div>
  );
};
