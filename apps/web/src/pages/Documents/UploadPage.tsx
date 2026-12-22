import axios from 'axios';
import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Layout } from '@/components/Layout/Layout';
import { UploadZone } from '@/components/Documents/UploadZone';
import { UploadProgress } from '@/components/Documents/UploadProgress';
import { useUploadStore } from '@/stores/uploadStore';
import { documentService } from '@/services/documentService';
import { Button } from '@ekos/ui';

export const UploadPage: React.FC = () => {
  const navigate = useNavigate();
  const { uploads, addUpload, updateUpload, removeUpload, clearCompleted } = useUploadStore();

  const handleFilesSelected = async (files: File[]) => {
    for (const file of files) {
      const uploadId = addUpload(file);

      try {
        updateUpload(uploadId, { status: 'uploading' });

        const document = await documentService.uploadDocument(file, (progress) => {
          updateUpload(uploadId, { progress });
        });

        updateUpload(uploadId, {
          status: 'processing',
          progress: 100,
          documentId: document.id,
        });

        // Poll for processing status
        pollProcessingStatus(uploadId, document.id);
      } catch (error: unknown) {
        const data = axios.isAxiosError(error) ? error.response?.data : undefined;
        const reason = data?.detail ?? data?.message;
        const errorMessage = typeof reason === 'string' ? reason : 'Upload failed. Please retry.';
        updateUpload(uploadId, {
          status: 'failed',
          error: errorMessage,
        });
      }
    }
  };

  const pollProcessingStatus = async (uploadId: string, documentId: string) => {
    const maxAttempts = 60; // 5 minutes with 5-second intervals
    let attempts = 0;

    const poll = setInterval(async () => {
      attempts++;

      try {
        const status = await documentService.getProcessingStatus(documentId);

        if (status.status === 'completed') {
          updateUpload(uploadId, { status: 'completed' });
          clearInterval(poll);
        } else if (status.status === 'failed') {
          updateUpload(uploadId, {
            status: 'failed',
            error: status.errorMessage || 'Processing failed',
          });
          clearInterval(poll);
        } else if (attempts >= maxAttempts) {
          updateUpload(uploadId, {
            status: 'failed',
            error: 'Processing timeout',
          });
          clearInterval(poll);
        }
      } catch {
        // Continue polling on error
        if (attempts >= maxAttempts) {
          updateUpload(uploadId, {
            status: 'failed',
            error: 'Failed to check status',
          });
          clearInterval(poll);
        }
      }
    }, 5000); // Poll every 5 seconds
  };

  const handleRetry = async (uploadId: string) => {
    const upload = uploads.find((u) => u.id === uploadId);
    if (upload) {
      removeUpload(uploadId);
      handleFilesSelected([upload.file]);
    }
  };

  const handleCancel = (uploadId: string) => {
    removeUpload(uploadId);
  };

  const completedCount = uploads.filter((u) => u.status === 'completed').length;
  const failedCount = uploads.filter((u) => u.status === 'failed').length;

  return (
    <Layout>
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">Upload Documents</h1>
            <p className="text-gray-600 mt-1">
              Upload documents for processing and indexing
            </p>
          </div>
          <Button variant="secondary" onClick={() => navigate('/documents')}>
            <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
            </svg>
            Back to Documents
          </Button>
        </div>

        {/* Upload zone */}
        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <UploadZone onFilesSelected={handleFilesSelected} />
        </div>

        {/* Supported formats */}
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
          <div className="flex items-start space-x-3">
            <svg className="w-5 h-5 text-blue-600 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <div className="flex-1">
              <p className="text-sm font-medium text-blue-900">Supported Formats</p>
              <p className="text-sm text-blue-700 mt-1">
                PDF, Word (.docx, .doc), Excel (.xlsx, .xls), PowerPoint (.pptx, .ppt),
                Images (.png, .jpg, .jpeg, .tiff), Text (.txt, .md), CSV
              </p>
            </div>
          </div>
        </div>

        {/* Upload progress */}
        {uploads.length > 0 && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-gray-900">
                Upload Progress ({uploads.length} {uploads.length === 1 ? 'file' : 'files'})
              </h2>
              {(completedCount > 0 || failedCount > 0) && (
                <button
                  onClick={clearCompleted}
                  className="text-sm text-gray-600 hover:text-gray-900"
                >
                  Clear {completedCount > 0 ? 'completed' : 'failed'}
                </button>
              )}
            </div>

            <UploadProgress
              uploads={uploads}
              onRetry={handleRetry}
              onCancel={handleCancel}
              onRemove={removeUpload}
            />

            {completedCount > 0 && (
              <div className="flex justify-center">
                <Button onClick={() => navigate('/documents')}>
                  View All Documents
                </Button>
              </div>
            )}
          </div>
        )}

        {/* Recent uploads note */}
        {uploads.length === 0 && (
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-8 text-center">
            <svg className="w-12 h-12 text-gray-400 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
            </svg>
            <p className="text-gray-600 mt-4">No uploads in progress</p>
            <p className="text-sm text-gray-500 mt-1">
              Select files above to start uploading
            </p>
          </div>
        )}
      </div>
    </Layout>
  );
};
