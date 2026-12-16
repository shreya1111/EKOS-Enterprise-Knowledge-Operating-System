import axios, { AxiosInstance } from 'axios';
import { API_CONFIG } from '@ekos/config';

// Reuses the same document/AI API base URL as documentService.ts (port 8000),
// since /search, /chat, /documents/search, /documents/similar are all served
// by the Python RAG API (Phase 3), not the Node.js auth API.
const DOCUMENT_API_BASE_URL = import.meta.env.VITE_DOCUMENT_API_URL || API_CONFIG.DOCUMENT_API_URL;

const ragApi: AxiosInstance = axios.create({
  baseURL: DOCUMENT_API_BASE_URL,
  timeout: 60000, // search/chat can take longer than typical CRUD calls (reranking, LLM)
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

ragApi.interceptors.request.use(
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
  (error) => Promise.reject(error)
);

ragApi.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('ekos_access_token');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export type SearchMode = 'semantic' | 'keyword' | 'hybrid';

export interface MetadataFilters {
  department?: string[];
  tags?: string[];
  author?: string[];
  document_type?: string[];
  security_classification?: string[];
  language?: string;
  document_id?: string;
  document_ids?: string[];
  date_from?: string;
  date_to?: string;
}

export interface SearchResultItem {
  chunk_id: string;
  document_id: string;
  document_title?: string;
  document_filename?: string;
  document_type?: string;
  chunk_text: string;
  highlighted_text?: string;
  page_number?: number;
  section?: string;
  heading?: string;
  vector_score?: number;
  bm25_score?: number;
  hybrid_score?: number;
  rerank_score?: number;
  final_score: number;
  department?: string;
  author?: string;
  tags?: string[];
  security_classification?: string;
  document_link?: string;
}

export interface SearchResponse {
  query: string;
  mode: SearchMode;
  results: SearchResultItem[];
  total_results: number;
  latency_ms: number;
  intent?: string;
  applied_filters?: MetadataFilters;
}

export interface SearchRequest {
  query: string;
  mode?: SearchMode;
  top_k?: number;
  filters?: MetadataFilters;
  rerank?: boolean;
  vector_weight?: number;
  bm25_weight?: number;
}

export const searchService = {
  async search(request: SearchRequest): Promise<SearchResponse> {
    const response = await ragApi.post<SearchResponse>('/search', {
      mode: 'hybrid',
      top_k: 10,
      rerank: true,
      ...request,
    });
    return response.data;
  },

  async searchDocuments(params: {
    query: string;
    page?: number;
    pageSize?: number;
    department?: string[];
    author?: string[];
    documentType?: string[];
  }) {
    const response = await ragApi.get('/documents/search', {
      params: {
        query: params.query,
        page: params.page || 1,
        page_size: params.pageSize || 20,
        department: params.department,
        author: params.author,
        document_type: params.documentType,
      },
    });
    return response.data;
  },

  async findSimilarDocuments(documentId: string, topK = 5) {
    const response = await ragApi.get('/documents/similar', {
      params: { document_id: documentId, top_k: topK },
    });
    return response.data;
  },
};

export { ragApi };
