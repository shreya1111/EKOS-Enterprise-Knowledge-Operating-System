import { API_CONFIG } from '@ekos/config';
import { ragApi, MetadataFilters, SearchResultItem } from './searchService';

const DOCUMENT_API_BASE_URL = import.meta.env.VITE_DOCUMENT_API_URL || API_CONFIG.DOCUMENT_API_URL;

export type ChatMessageRole = 'user' | 'assistant' | 'system';

export interface Citation {
  citation_index: number;
  document_id: string;
  document_title?: string;
  document_filename?: string;
  chunk_id: string;
  page_number?: number;
  section?: string;
  similarity_score: number;
  excerpt: string;
  document_link?: string;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: ChatMessageRole;
  content: string;
  citations?: Citation[];
  model_used?: string;
  provider_used?: string;
  token_count?: number;
  latency_ms?: number;
  created_at: string;
}

export interface ChatResponse {
  session_id: string;
  message: ChatMessage;
  suggested_questions?: string[];
}

export interface ChatSession {
  id: string;
  title?: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ChatHistoryResponse {
  session: ChatSession;
  messages: ChatMessage[];
}

export interface ChatSessionListResponse {
  sessions: ChatSession[];
  total: number;
  page: number;
  page_size: number;
}

export interface SendChatMessageRequest {
  message: string;
  session_id?: string;
  filters?: MetadataFilters;
  top_k?: number;
  provider?: string;
  model?: string;
  regenerate_message_id?: string;
}

/** SSE stream event envelope matching the backend's StreamEvent schema. */
export type StreamEvent =
  | { type: 'start'; data: { session_id: string } }
  | { type: 'token'; data: { delta: string } }
  | { type: 'citations'; data: { citations: Citation[] } }
  | { type: 'suggested_questions'; data: { questions: string[] } }
  | { type: 'error'; data: { message: string } }
  | { type: 'done'; data: { message_id: string; session_id: string } };

export const chatService = {
  async sendMessage(request: SendChatMessageRequest): Promise<ChatResponse> {
    const response = await ragApi.post<ChatResponse>('/chat', request);
    return response.data;
  },

  /**
   * Stream a chat response via Server-Sent Events.
   *
   * Uses `fetch` directly (rather than the shared axios instance) because
   * axios does not expose a readable byte stream for SSE parsing in the
   * browser. Auth/organization headers are attached manually to match the
   * behavior of the axios interceptors in searchService.ts.
   *
   * @param onEvent called for each parsed StreamEvent as it arrives
   * @param signal optional AbortSignal to interrupt generation (see
   *        "Interrupt Generation" requirement) -- pass an AbortController's
   *        signal and call `controller.abort()` to stop the stream early.
   */
  async streamMessage(
    request: SendChatMessageRequest,
    onEvent: (event: StreamEvent) => void,
    signal?: AbortSignal
  ): Promise<void> {
    const token = localStorage.getItem('ekos_access_token');
    const organizationId = localStorage.getItem('ekos_organization_id');

    const response = await fetch(`${DOCUMENT_API_BASE_URL}/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(organizationId ? { 'x-organization-id': organizationId } : {}),
      },
      body: JSON.stringify(request),
      signal,
      credentials: 'include',
    });

    if (!response.ok || !response.body) {
      let detail = `Chat stream failed with status ${response.status}`;
      try {
        const errorBody = await response.json();
        detail = errorBody.detail || detail;
      } catch {
        // response body wasn't JSON; keep default detail
      }
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      // SSE frames are separated by a blank line ("\n\n").
      const frames = buffer.split('\n\n');
      buffer = frames.pop() || '';

      for (const frame of frames) {
        const line = frame.trim();
        if (!line.startsWith('data:')) continue;

        const jsonPart = line.slice(5).trim();
        if (!jsonPart) continue;

        try {
          const event: StreamEvent = JSON.parse(jsonPart);
          onEvent(event);
        } catch (err) {
          // Skip malformed frames rather than aborting the whole stream.
          console.warn('Failed to parse SSE frame', err, jsonPart);
        }
      }
    }
  },

  async getHistory(sessionId: string): Promise<ChatHistoryResponse> {
    const response = await ragApi.get<ChatHistoryResponse>('/chat/history', {
      params: { session_id: sessionId },
    });
    return response.data;
  },

  async listSessions(page = 1, pageSize = 20): Promise<ChatSessionListResponse> {
    const response = await ragApi.get<ChatSessionListResponse>('/chat/sessions', {
      params: { page, page_size: pageSize },
    });
    return response.data;
  },

  async deleteHistory(sessionId: string): Promise<void> {
    await ragApi.delete('/chat/history', { params: { session_id: sessionId } });
  },
};

export type { SearchResultItem };
