import React from 'react';
import { UploadFile } from '@/stores/uploadStore';

interface UploadProgressProps {
  uploads: UploadFile[];
  onRetry?: (id: string) => void;
  onCancel?: (id: string) => void;
  onRemove?: (id: string) => void;
}

const getStatusColor = (status: UploadFile['status']) => {
  switch (status) {
    case 'completed':
      return 'text-green-600 bg-green-50';
    case 'failed':
      return 'text-red-600 bg-red-50';
    case 'uploading':
    case 'processing':
      return 'text-blue-600 bg-blue-50';
    default:
      return 'text-gray-600 bg-gray-50';
  }
};

const getStatusIcon = (status: UploadFile['status']) => {
  switch (status) {
    case 'completed':
      return (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
        </svg>
      );
    case 'failed':
      return (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
        </svg>
      );
    case 'uploading':
    case 'processing':
      return (
        <svg className="w-5 h-5 animate-spin" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
        </svg>
      );
    default:
      return (
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      );
  }
};

const formatFileSize = (bytes: number): string => {
  if (bytes === 0) return '0 Bytes';
  const k = 1024;
  const sizes = ['Bytes', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
};

export const UploadProgress: React.FC<UploadProgressProps> = ({
  uploads,
  onRetry,
  onCancel,
  onRemove,
}) => {
  if (uploads.length === 0) return null;

  return (
    <div className="space-y-3">
      {uploads.map((upload) => (
        <div
          key={upload.id}
          className="bg-white border border-gray-200 rounded-lg p-4 shadow-sm"
        >
          <div className="flex items-start space-x-3">
            <div className={`p-2 rounded-lg flex-shrink-0 ${getStatusColor(upload.status)}`}>
              {getStatusIcon(upload.status)}
            </div>

            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between mb-1">
                <p className="text-sm font-medium text-gray-900 truncate">
                  {upload.file.name}
                </p>
                <span className="text-xs text-gray-500 ml-2">
                  {formatFileSize(upload.file.size)}
                </span>
              </div>

              {upload.status === 'uploading' && (
                <div className="space-y-1">
                  <div className="w-full bg-gray-200 rounded-full h-2">
                    <div
                      className="bg-primary-600 h-2 rounded-full transition-all duration-300"
                      style={{ width: `${upload.progress}%` }}
                    />
                  </div>
                  <p className="text-xs text-gray-600">{upload.progress}% uploaded</p>
                </div>
              )}

              {upload.status === 'processing' && (
                <p className="text-xs text-blue-600">Processing document...</p>
              )}

              {upload.status === 'completed' && (
                <p className="text-xs text-green-600">Upload completed successfully</p>
              )}

              {upload.status === 'failed' && upload.error && (
                <p className="text-xs text-red-600">{upload.error}</p>
              )}
            </div>

            <div className="flex items-center space-x-2 flex-shrink-0">
              {upload.status === 'failed' && onRetry && (
                <button
                  onClick={() => onRetry(upload.id)}
                  className="p-1 text-gray-400 hover:text-gray-600 transition-colors"
                  title="Retry upload"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                  </svg>
                </button>
              )}

              {(upload.status === 'uploading' || upload.status === 'pending') && onCancel && (
                <button
                  onClick={() => onCancel(upload.id)}
                  className="p-1 text-gray-400 hover:text-red-600 transition-colors"
                  title="Cancel upload"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              )}

              {(upload.status === 'completed' || upload.status === 'failed') && onRemove && (
                <button
                  onClick={() => onRemove(upload.id)}
                  className="p-1 text-gray-400 hover:text-gray-600 transition-colors"
                  title="Remove from list"
                >
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
};
