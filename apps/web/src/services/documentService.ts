import axios, { AxiosInstance } from 'axios';
import { API_CONFIG } from '@ekos/config';
import { Document } from '@/stores/documentStore';

// Use Vite environment variable for document API if available
const DOCUMENT_API_BASE_URL = import.meta.env.VITE_DOCUMENT_API_URL || API_CONFIG.DOCUMENT_API_URL;

// Create separate axios instance for document API
const documentApi: AxiosInstance = axios.create({
  baseURL: DOCUMENT_API_BASE_URL,
  timeout: API_CONFIG.TIMEOUT,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor - add auth token and organization
documentApi.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('ekos_access_token');
    const organizationId = localStorage.getItem('ekos_organization_id');

    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    if (organizationId && config.headers) {
      config.headers['x-organization-id'] = organizationId;
    }

    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor - handle 401
documentApi.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401) {
      // Redirect to login
      localStorage.removeItem('ekos_access_token');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export interface DocumentListResponse {
  documents: Document[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface DocumentMetadata {
  key: string;
  value: string;
  valueType: string;
  source: string;
  confidence: number;
}

export interface ProcessingStatus {
  documentId: string;
  status: string;
  progressPercent: number;
  progressMessage?: string;
  errorMessage?: string;
  startedAt?: string;
  completedAt?: string;
}

export const documentService = {
  async uploadDocument(file: File, onProgress?: (progress: number) => void): Promise<Document> {
    const formData = new FormData();
    formData.append('file', file);

    const response = await documentApi.post('/documents/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && onProgress) {
          const progress = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          onProgress(progress);
        }
      },
    });

    // Backend returns DocumentUploadResponse with document_id
    // We need to fetch the full document details
    const uploadResponse = response.data;
    
    // Fetch full document details
    const documentDetails = await documentApi.get(`/documents/${uploadResponse.document_id}`);
    return documentDetails.data;
  },

  async listDocuments(params?: {
    page?: number;
    pageSize?: number;
    status?: string;
    type?: string;
  }): Promise<DocumentListResponse> {
    const response = await documentApi.get('/documents', { 
      params: {
        page: params?.page || 1,
        page_size: params?.pageSize || 20,
        status_filter: params?.status,
        document_type: params?.type,
      }
    });
    return response.data;
  },

  async getDocument(id: string): Promise<Document> {
    const response = await documentApi.get(`/documents/${id}`);
    return response.data;
  },

  async deleteDocument(id: string): Promise<void> {
    await documentApi.delete(`/documents/${id}`);
  },

  async getProcessingStatus(id: string): Promise<ProcessingStatus> {
    const response = await documentApi.get(`/documents/${id}/status`);
    return response.data;
  },

  async reprocessDocument(id: string): Promise<{ jobId: string }> {
    const response = await documentApi.post(`/documents/${id}/reprocess`);
    return response.data.data; // Extract data from SuccessResponse
  },

  async getDocumentMetadata(id: string): Promise<{ metadata: DocumentMetadata[] }> {
    const response = await documentApi.get(`/documents/${id}/metadata`);
    return response.data;
  },

  async getDocumentChunks(id: string, params?: { page?: number; pageSize?: number }) {
    const response = await documentApi.get(`/documents/${id}/chunks`, { 
      params: {
        page: params?.page || 1,
        page_size: params?.pageSize || 50,
      }
    });
    return response.data;
  },
};
