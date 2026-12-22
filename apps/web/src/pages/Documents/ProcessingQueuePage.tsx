import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Layout } from '@/components/Layout/Layout';
import { documentService } from '@/services/documentService';
import { StatusBadge } from '@/components/Documents/StatusBadge';

export const ProcessingQueuePage: React.FC = () => {
  const { data, isLoading } = useQuery({
    queryKey: ['processing-documents'],
    queryFn: () => documentService.listDocuments({ status: 'processing' }),
    refetchInterval: 5000, // Refresh every 5 seconds
  });

  const formatDate = (date: string) => {
    return new Date(date).toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  return (
    <Layout>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">Processing Queue</h1>
            <p className="text-gray-600 mt-1">
              Monitor document processing status in real-time
            </p>
          </div>
          <Link to="/documents" className="text-primary-600 hover:text-primary-700 font-medium">
            ← Back to Documents
          </Link>
        </div>

        {/* Stats */}
        {data && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-white rounded-lg border border-gray-200 p-4">
              <p className="text-sm text-gray-600">In Queue</p>
              <p className="text-2xl font-bold text-gray-900 mt-1">{data.total}</p>
            </div>
            <div className="bg-white rounded-lg border border-gray-200 p-4">
              <p className="text-sm text-gray-600">Processing</p>
              <p className="text-2xl font-bold text-yellow-600 mt-1">
                {data.documents.filter(d => ['processing', 'parsing', 'ocr_processing'].includes(d.processingStatus)).length}
              </p>
            </div>
            <div className="bg-white rounded-lg border border-gray-200 p-4">
              <p className="text-sm text-gray-600">Pending</p>
              <p className="text-2xl font-bold text-blue-600 mt-1">
                {data.documents.filter(d => d.processingStatus === 'pending').length}
              </p>
            </div>
          </div>
        )}

        {/* Queue */}
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
          {isLoading ? (
            <div className="p-12 text-center">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600 mx-auto"></div>
              <p className="text-gray-600 mt-4">Loading processing queue...</p>
            </div>
          ) : data && data.documents.length > 0 ? (
            <div className="divide-y divide-gray-200">
              {data.documents.map((doc) => (
                <div key={doc.id} className="p-6 hover:bg-gray-50">
                  <div className="flex items-start justify-between">
                    <div className="flex-1 min-w-0">
                      <Link
                        to={`/documents/${doc.id}`}
                        className="text-lg font-medium text-gray-900 hover:text-primary-600"
                      >
                        {doc.title || doc.originalFilename}
                      </Link>
                      <div className="flex items-center space-x-4 mt-2 text-sm text-gray-600">
                        <span className="uppercase">{doc.documentType}</span>
                        <span>•</span>
                        <span>{formatDate(doc.createdAt)}</span>
                      </div>
                    </div>
                    <StatusBadge status={doc.processingStatus} />
                  </div>

                  {/* Progress indicator */}
                  {doc.processingStatus !== 'pending' && (
                    <div className="mt-4">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm text-gray-600">Processing...</span>
                      </div>
                      <div className="w-full bg-gray-200 rounded-full h-2">
                        <div className="bg-primary-600 h-2 rounded-full animate-pulse" style={{ width: '60%' }} />
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="p-12 text-center">
              <svg className="w-16 h-16 text-gray-400 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <h3 className="text-lg font-medium text-gray-900 mt-4">Queue is empty</h3>
              <p className="text-gray-600 mt-2">No documents are currently being processed</p>
              <Link to="/documents/upload" className="text-primary-600 hover:text-primary-700 font-medium mt-4 inline-block">
                Upload Documents →
              </Link>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
};
