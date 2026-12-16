import { ragApi } from './searchService';

// Phase 4: Knowledge Graph API client. Reuses the shared `ragApi` axios
// instance from searchService.ts (same base URL/auth/org header
// interceptors -- the graph endpoints are served by the same Python AI API
// under /api/v1/graph/*).

export type NodeLabel =
  | 'Organization' | 'Department' | 'Employee' | 'Project' | 'Document' | 'Policy'
  | 'Meeting' | 'Task' | 'Contract' | 'Customer' | 'Vendor' | 'Invoice' | 'Asset'
  | 'Application' | 'Repository' | 'API' | 'Event';

export type RelationshipType =
  | 'BELONGS_TO' | 'OWNS' | 'WORKS_ON' | 'MANAGES' | 'REPORTS_TO' | 'CREATED' | 'UPDATED'
  | 'APPROVED' | 'DEPENDS_ON' | 'MENTIONS' | 'RELATED_TO' | 'REFERENCES' | 'ASSIGNED_TO'
  | 'PART_OF' | 'USES';

export interface GraphNode {
  id: string;
  label: string;
  name: string;
  normalized_name: string;
  organization_id: string;
  attributes: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
}

export interface GraphRelationship {
  id: string;
  type: string;
  source_id: string;
  target_id: string;
  organization_id: string;
  confidence?: number;
  source_document_id?: string;
  attributes: Record<string, unknown>;
  created_at?: string;
}

export interface GraphPath {
  nodes: GraphNode[];
  relationships: GraphRelationship[];
  length: number;
}

export interface Subgraph {
  nodes: GraphNode[];
  relationships: GraphRelationship[];
}

export interface GraphBuildResponse {
  nodes_created: number;
  nodes_merged: number;
  relationships_created: number;
  relationships_merged: number;
  entities_extracted: number;
  relationships_extracted: number;
  latency_ms: number;
  errors: string[];
}

export interface GraphStats {
  total_nodes: number;
  total_relationships: number;
  nodes_by_label: Record<string, number>;
}

export const graphService = {
  async build(texts: string[], documentId?: string): Promise<GraphBuildResponse> {
    const response = await ragApi.post<GraphBuildResponse>('/graph/build', { texts, document_id: documentId });
    return response.data;
  },

  async searchNodes(query: string, limit = 25): Promise<{ nodes: GraphNode[]; total: number }> {
    const response = await ragApi.get('/graph/search', { params: { query, limit } });
    return response.data;
  },

  async getNode(nodeId: string): Promise<GraphNode> {
    const response = await ragApi.get<GraphNode>(`/graph/node/${nodeId}`);
    return response.data;
  },

  async entityLookup(nodeId: string): Promise<{ node: GraphNode; relationships: GraphRelationship[] }> {
    const response = await ragApi.get(`/graph/node/${nodeId}/lookup`);
    return response.data;
  },

  async neighbors(nodeId: string, hops = 1, limit = 50): Promise<Subgraph> {
    const response = await ragApi.get<Subgraph>('/graph/neighbors', { params: { node_id: nodeId, hops, limit } });
    return response.data;
  },

  async shortestPath(sourceId: string, targetId: string, maxHops = 6): Promise<GraphPath> {
    const response = await ragApi.get<GraphPath>('/graph/path', {
      params: { source_id: sourceId, target_id: targetId, max_hops: maxHops },
    });
    return response.data;
  },

  async subgraph(nodeIds: string[], hops = 1): Promise<Subgraph> {
    const response = await ragApi.get<Subgraph>('/graph/subgraph', {
      params: { node_ids: nodeIds.join(','), hops },
    });
    return response.data;
  },

  async dependencies(nodeId: string, reverse = false, maxHops = 5) {
    const response = await ragApi.get('/graph/dependencies', {
      params: { node_id: nodeId, reverse, max_hops: maxHops },
    });
    return response.data as { node_id: string; reverse: boolean; dependencies: GraphNode[]; total: number };
  },

  async stats(): Promise<GraphStats> {
    const response = await ragApi.get<GraphStats>('/graph/stats');
    return response.data;
  },
};
