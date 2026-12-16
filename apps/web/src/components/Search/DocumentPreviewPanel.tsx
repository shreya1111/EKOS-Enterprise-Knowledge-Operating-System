import React from 'react';
import { SearchResultItem } from '@/services/searchService';

interface DocumentPreviewPanelProps {
  result: SearchResultItem | null;
  onClose: () => void;
}

export const DocumentPreviewPanel: React.FC<DocumentPreviewPanelProps> = ({ result, onClose }) => {
  if (!result) {
    return (
      <div className="hidden lg:flex lg:w-96 flex-shrink-0 bg-white rounded-lg border border-gray-200 items-center justify-center p-8 text-center">
        <div>
          <svg className="w-12 h-12 text-gray-300 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
          <p className="text-sm text-gray-500 mt-3">Select a result to preview its source</p>
        </div>
      </div>
    );
  }

  return (
    <div className="w-full lg:w-96 flex-shrink-0 bg-white rounded-lg border border-gray-200 flex flex-col max-h-[calc(100vh-200px)]">
      <div className="flex items-start justify-between p-4 border-b border-gray-200">
        <div className="min-w-0">
          <h3 className="font-medium text-gray-900 truncate">
            {result.document_title || result.document_filename}
          </h3>
          <p className="text-xs text-gray-500 mt-0.5">
            {result.document_type?.toUpperCase()} {result.page_number ? `· Page ${result.page_number}` : ''}
          </p>
        </div>
        <button onClick={onClose} className="text-gray-400 hover:text-gray-600 flex-shrink-0">
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {result.section && (
          <div>
            <p className="text-xs font-medium text-gray-500 uppercase">Section</p>
            <p className="text-sm text-gray-800">{result.section}</p>
          </div>
        )}

        <div>
          <p className="text-xs font-medium text-gray-500 uppercase">Excerpt</p>
          <p className="text-sm text-gray-800 whitespace-pre-wrap leading-relaxed">{result.chunk_text}</p>
        </div>

        <div className="grid grid-cols-2 gap-3 pt-2 border-t border-gray-100">
          {result.vector_score !== undefined && result.vector_score !== null && (
            <div>
              <p className="text-xs text-gray-500">Vector Score</p>
              <p className="text-sm font-medium text-gray-900">{(result.vector_score * 100).toFixed(1)}%</p>
            </div>
          )}
          {result.bm25_score !== undefined && result.bm25_score !== null && (
            <div>
              <p className="text-xs text-gray-500">Keyword Score</p>
              <p className="text-sm font-medium text-gray-900">{(result.bm25_score * 100).toFixed(1)}%</p>
            </div>
          )}
          {result.rerank_score !== undefined && result.rerank_score !== null && (
            <div>
              <p className="text-xs text-gray-500">Rerank Score</p>
              <p className="text-sm font-medium text-gray-900">{(result.rerank_score * 100).toFixed(1)}%</p>
            </div>
          )}
          <div>
            <p className="text-xs text-gray-500">Final Score</p>
            <p className="text-sm font-medium text-primary-700">{(result.final_score * 100).toFixed(1)}%</p>
          </div>
        </div>
      </div>

      {result.document_link && (
        <div className="p-4 border-t border-gray-200">
          <a
            href={result.document_link}
            target="_blank"
            rel="noreferrer"
            className="block w-full text-center px-4 py-2 bg-primary-600 text-white rounded-lg text-sm font-medium hover:bg-primary-700"
          >
            Open Full Document
          </a>
        </div>
      )}
    </div>
  );
};
