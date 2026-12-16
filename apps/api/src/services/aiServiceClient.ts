import axios, { AxiosInstance } from 'axios';
import { logger } from '@/utils/logger';
import { workflowConfig } from '@/config/workflowConfig';

/**
 * Server-to-server HTTP client for calling the existing Phase 3 (RAG/Search)
 * and Phase 4 (Knowledge Graph/Agents) APIs exposed by apps/ai (port 8000).
 *
 * This is the ONLY way Phase 5 touches AI functionality -- no RAG, search,
 * knowledge graph, or agent logic is reimplemented here. Every method below
 * is a thin pass-through to an existing apps/ai REST endpoint.
 *
 * No client-to-server HTTP client existed between apps/api and apps/ai
 * before this file (confirmed via codebase search) -- all prior axios usage
 * was browser-only (apps/web calling either service directly). Auth: apps/ai
 * requires a Bearer JWT (validated with the SAME secret as this Node API,
 * per apps/ai/api/dependencies.py) plus an `x-organization-id` header, so
 * callers must pass through the acting user's token and organization id.
 */
class AIServiceClient {
  private readonly client: AxiosInstance;

  constructor() {
    this.client = axios.create({
      baseURL: workflowConfig.aiService.baseUrl,
      timeout: workflowConfig.aiService.timeoutMs,
    });
  }

  private authHeaders(accessToken: string, organizationId: string) {
    return {
      Authorization: `Bearer ${accessToken}`,
      'x-organization-id': organizationId,
    };
  }

  /** Phase 3: run a non-streaming conversational RAG chat turn. */
  async chat(
    accessToken: string,
    organizationId: string,
    payload: { message: string; session_id?: string; top_k?: number }
  ) {
    const response = await this.client.post('/chat', payload, {
      headers: this.authHeaders(accessToken, organizationId),
    });
    return response.data;
  }

  /** Phase 3: hybrid/semantic/keyword enterprise search over document chunks. */
  async search(
    accessToken: string,
    organizationId: string,
    payload: { query: string; mode?: string; top_k?: number }
  ) {
    const response = await this.client.post('/search', payload, {
      headers: this.authHeaders(accessToken, organizationId),
    });
    return response.data;
  }

  /** Phase 4: run the full multi-agent workflow for a query. */
  async agentChat(
    accessToken: string,
    organizationId: string,
    payload: { message: string; session_id?: string }
  ) {
    const response = await this.client.post('/agents/chat', payload, {
      headers: this.authHeaders(accessToken, organizationId),
    });
    return response.data;
  }

  /** Phase 4: free-text knowledge graph node search. */
  async graphSearch(accessToken: string, organizationId: string, query: string, limit = 25) {
    const response = await this.client.get('/graph/search', {
      params: { query, limit },
      headers: this.authHeaders(accessToken, organizationId),
    });
    return response.data;
  }

  /**
   * Phase 2 (document ingestion, not re-implemented here): soft-delete /
   * archive a document via apps/ai's existing DELETE /documents/{id}
   * endpoint. Used by the "Archive Document" workflow action -- no document
   * lifecycle logic is added on the Node side.
   */
  async archiveDocument(accessToken: string, organizationId: string, documentId: string) {
    const response = await this.client.delete(`/documents/${documentId}`, {
      headers: this.authHeaders(accessToken, organizationId),
    });
    return response.data;
  }

  /** Generic "Call AI" workflow action: dispatch to one of the above by name. */
  async invoke(
    accessToken: string,
    organizationId: string,
    capability: 'chat' | 'search' | 'agent_chat' | 'graph_search',
    input: Record<string, unknown>
  ) {
    try {
      switch (capability) {
        case 'chat':
          return await this.chat(accessToken, organizationId, input as { message: string });
        case 'search':
          return await this.search(accessToken, organizationId, input as { query: string });
        case 'agent_chat':
          return await this.agentChat(accessToken, organizationId, input as { message: string });
        case 'graph_search':
          return await this.graphSearch(accessToken, organizationId, input.query as string);
        default:
          throw new Error(`Unknown AI capability: ${capability}`);
      }
    } catch (error) {
      logger.error('AI service call failed', { capability, error: (error as Error).message });
      throw error;
    }
  }
}

export const aiServiceClient = new AIServiceClient();
