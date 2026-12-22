import { create } from 'zustand';
import { GraphNode, GraphRelationship } from '@/services/graphService';

interface GraphState {
  nodes: GraphNode[];
  relationships: GraphRelationship[];
  selectedNode: GraphNode | null;
  selectedRelationship: GraphRelationship | null;
  searchQuery: string;
  isLoading: boolean;
  error: string | null;

  setGraphData: (nodes: GraphNode[], relationships: GraphRelationship[]) => void;
  mergeGraphData: (nodes: GraphNode[], relationships: GraphRelationship[]) => void;
  selectNode: (node: GraphNode | null) => void;
  selectRelationship: (rel: GraphRelationship | null) => void;
  setSearchQuery: (query: string) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
  reset: () => void;
}

export const useGraphStore = create<GraphState>((set) => ({
  nodes: [],
  relationships: [],
  selectedNode: null,
  selectedRelationship: null,
  searchQuery: '',
  isLoading: false,
  error: null,

  setGraphData: (nodes, relationships) => set({ nodes, relationships }),

  mergeGraphData: (newNodes, newRelationships) =>
    set((state) => {
      const nodeIds = new Set(state.nodes.map((n) => n.id));
      const relIds = new Set(state.relationships.map((r) => r.id));
      return {
        nodes: [...state.nodes, ...newNodes.filter((n) => !nodeIds.has(n.id))],
        relationships: [...state.relationships, ...newRelationships.filter((r) => !relIds.has(r.id))],
      };
    }),

  selectNode: (node) => set({ selectedNode: node, selectedRelationship: null }),
  selectRelationship: (rel) => set({ selectedRelationship: rel, selectedNode: null }),
  setSearchQuery: (searchQuery) => set({ searchQuery }),
  setLoading: (isLoading) => set({ isLoading }),
  setError: (error) => set({ error }),

  reset: () =>
    set({
      nodes: [], relationships: [], selectedNode: null, selectedRelationship: null,
      searchQuery: '', isLoading: false, error: null,
    }),
}));
