import React from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Layout } from '@/components/Layout/Layout';
import { documentService } from '@/services/documentService';
import { StatusBadge } from '@/components/Documents/StatusBadge';
import { Button } from '@ekos/ui';

export const DocumentDetailsPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: document, isLoading: loadingDoc } = useQuery({
    queryKey: ['document', id],
    queryFn: () => documentService.getDocument(id!),
    enabled: !!id,
  });

  const { data: metadata } = useQuery({
    queryKey: ['document-metadata', id],
    queryFn: () => documentService.getDocumentMetadata(id!),
    enabled: !!id,
  });

  const { data: status } = useQuery({
    queryKey: ['document-status', id],
    queryFn: () => documentService.getProcessingStatus(id!),
    enabled: !!id,
    refetchInterval: (query) => {
      const data = query.state.data;
      return data?.status === 'processing' || data?.status === 'pending' ? 5000 : false;
    },
  });

  const handleDelete = async () => {
    if (confirm('Are you sure you want to delete this document?')) {
      try {
        await documentService.deleteDocument(id!);
        queryClient.invalidateQueries({ queryKey: ['documents'] });
        navigate('/documents');
      } catch (error) {
        console.error('Failed to delete document:', error);
      }
    }
  };

  const handleReprocess = async () => {
    try {
      await documentService.reprocessDocument(id!);
      queryClient.invalidateQueries({ queryKey: ['document-status', id] });
    } catch (error) {
      console.error('Failed to reprocess document:', error);
    }
  };

  const formatDate = (date: string) => {
    return new Date(date).toLocaleString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
  };

  if (loadingDoc) {
    return (
      <Layout>
        <div className="flex items-center justify-center h-96">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600"></div>
        </div>
      </Layout>
    );
  }

  if (!document) {
    return (
      <Layout>
        <div className="text-center py-12">
          <h2 className="text-2xl font-bold text-gray-900">Document not found</h2>
          <Link to="/documents" className="text-primary-600 hover:text-primary-700 mt-4 inline-block">
            Back to Documents
          </Link>
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-start justify-between">
          <div className="flex-1">
            <div className="flex items-center space-x-3 mb-2">
              <Link
                to="/documents"
                className="text-gray-600 hover:text-gray-900"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
                </svg>
              </Link>
              <h1 className="text-3xl font-bold text-gray-900">
                {document.title || document.originalFilename}
              </h1>
            </div>
            <div className="flex items-center space-x-4 text-sm text-gray-600">
              <span>{formatFileSize(document.fileSize)}</span>
              <span>•</span>
              <span className="uppercase">{document.documentType}</span>
              <span>•</span>
              <span>Uploaded {formatDate(document.createdAt)}</span>
            </div>
          </div>
          <div className="flex items-center space-x-2">
            {status?.status === 'failed' && (
              <Button variant="secondary" onClick={handleReprocess}>
                <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                </svg>
                Reprocess
              </Button>
            )}
            <button
              onClick={handleDelete}
              className="px-4 py-2 text-red-600 hover:bg-red-50 rounded-lg font-medium transition-colors"
            >
              Delete
            </button>
          </div>
        </div>

        {/* Processing status */}
        {status && (
          <div className="bg-white rounded-lg border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Processing Status</h2>
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-3">
                  <StatusBadge status={status.status} />
                  {status.progressMessage && (
                    <span className="text-sm text-gray-600">{status.progressMessage}</span>
                  )}
                </div>
                <span className="text-sm font-medium text-gray-900">{status.progressPercent}%</span>
              </div>

              {status.progressPercent > 0 && (
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-primary-600 h-2 rounded-full transition-all duration-300"
                    style={{ width: `${status.progressPercent}%` }}
                  />
                </div>
              )}

              {status.errorMessage && (
                <div className="p-4 bg-red-50 border border-red-200 rounded-lg">
                  <p className="text-sm text-red-800">{status.errorMessage}</p>
                </div>
              )}

              <div className="grid grid-cols-2 gap-4 pt-4 border-t border-gray-200">
                {status.startedAt && (
                  <div>
                    <p className="text-sm text-gray-600">Started</p>
                    <p className="text-sm font-medium text-gray-900">{formatDate(status.startedAt)}</p>
                  </div>
                )}
                {status.completedAt && (
                  <div>
                    <p className="text-sm text-gray-600">Completed</p>
                    <p className="text-sm font-medium text-gray-900">{formatDate(status.completedAt)}</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Document information */}
        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Document Information</h2>
          <dl className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <dt className="text-sm text-gray-600">Original Filename</dt>
              <dd className="text-sm font-medium text-gray-900 mt-1">{document.originalFilename}</dd>
            </div>
            {document.title && (
              <div>
                <dt className="text-sm text-gray-600">Title</dt>
                <dd className="text-sm font-medium text-gray-900 mt-1">{document.title}</dd>
              </div>
            )}
            {document.author && (
              <div>
                <dt className="text-sm text-gray-600">Author</dt>
                <dd className="text-sm font-medium text-gray-900 mt-1">{document.author}</dd>
              </div>
            )}
            {document.department && (
              <div>
                <dt className="text-sm text-gray-600">Department</dt>
                <dd className="text-sm font-medium text-gray-900 mt-1">{document.department}</dd>
              </div>
            )}
            {document.pageCount && (
              <div>
                <dt className="text-sm text-gray-600">Pages</dt>
                <dd className="text-sm font-medium text-gray-900 mt-1">{document.pageCount}</dd>
              </div>
            )}
            {document.wordCount && (
              <div>
                <dt className="text-sm text-gray-600">Word Count</dt>
                <dd className="text-sm font-medium text-gray-900 mt-1">{document.wordCount.toLocaleString()}</dd>
              </div>
            )}
          </dl>
        </div>

        {/* Metadata */}
        {metadata && metadata.metadata.length > 0 && (
          <div className="bg-white rounded-lg border border-gray-200 p-6">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">Extracted Metadata</h2>
            <div className="space-y-3">
              {metadata.metadata.map((item, index) => (
                <div key={index} className="flex items-start justify-between py-2 border-b border-gray-100 last:border-0">
                  <div className="flex-1">
                    <dt className="text-sm text-gray-600 capitalize">{item.key.replace(/_/g, ' ')}</dt>
                    <dd className="text-sm font-medium text-gray-900 mt-1">{item.value}</dd>
                  </div>
                  <div className="flex items-center space-x-2 ml-4">
                    <span className="text-xs text-gray-500">{item.source}</span>
                    {item.confidence && (
                      <span className="text-xs text-gray-500">({item.confidence}%)</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
};
