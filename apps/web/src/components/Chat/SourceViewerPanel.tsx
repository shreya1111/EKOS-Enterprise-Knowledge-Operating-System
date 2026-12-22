import React from 'react';
import { Citation } from '@/services/chatService';

interface SourceViewerPanelProps {
  citation: Citation | null;
  onClose: () => void;
}

/** Slide-over panel showing full citation detail (document, page, section,
 * similarity score, highlighted excerpt, and a link to the source document). */
export const SourceViewerPanel: React.FC<SourceViewerPanelProps> = ({ citation, onClose }) => {
  if (!citation) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-label="Source viewer">
      <div className="absolute inset-0 bg-gray-900/40" onClick={onClose} />

      <div className="relative w-full max-w-md bg-white h-full shadow-xl flex flex-col">
        <div className="flex items-start justify-between p-4 border-b border-gray-200">
          <div>
            <p className="text-xs font-medium text-primary-600 uppercase tracking-wide">
              Source [{citation.citation_index}]
            </p>
            <h3 className="font-semibold text-gray-900 mt-1">
              {citation.document_title || citation.document_filename}
            </h3>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          <div className="flex items-center gap-3 text-sm text-gray-600">
            {citation.page_number && <span>Page {citation.page_number}</span>}
            {citation.section && <span>{citation.section}</span>}
            <span className="ml-auto text-xs font-semibold text-primary-700 bg-primary-50 px-2 py-1 rounded-full">
              {(citation.similarity_score * 100).toFixed(0)}% match
            </span>
          </div>

          <div>
            <p className="text-xs font-medium text-gray-500 uppercase mb-1">Excerpt</p>
            <p className="text-sm text-gray-800 whitespace-pre-wrap leading-relaxed bg-gray-50 rounded-lg p-3">
              {citation.excerpt}
            </p>
          </div>

          <p className="text-xs text-gray-400">Chunk ID: {citation.chunk_id}</p>
        </div>

        {citation.document_link && (
          <div className="p-4 border-t border-gray-200">
            <a
              href={citation.document_link}
              target="_blank"
              rel="noreferrer"
              className="block w-full text-center px-4 py-2 bg-primary-600 text-white rounded-lg text-sm font-medium hover:bg-primary-700"
            >
              Open Full Document
            </a>
          </div>
        )}
      </div>
    </div>
  );
};
