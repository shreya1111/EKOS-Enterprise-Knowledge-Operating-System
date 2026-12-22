import { create } from 'zustand';
import type { Node, Edge } from 'reactflow';

/**
 * Zustand store backing the React Flow workflow builder, including a bounded
 * undo/redo history (Undo/Redo requirement). History snapshots are pushed on
 * every structural change (node/edge add, delete, connect) rather than on
 * every drag tick, so undo steps correspond to meaningful user actions.
 */
interface Snapshot {
  nodes: Node[];
  edges: Edge[];
}

const MAX_HISTORY = 50;

interface WorkflowBuilderState {
  nodes: Node[];
  edges: Edge[];
  selectedNodeId: string | null;
  past: Snapshot[];
  future: Snapshot[];
  isDirty: boolean;

  setNodes: (nodes: Node[]) => void;
  setEdges: (edges: Edge[]) => void;
  /** Replace the whole graph without recording history (e.g. loading from server). */
  loadGraph: (nodes: Node[], edges: Edge[]) => void;
  /** Record the current state into history before applying a structural change. */
  commit: () => void;
  addNode: (node: Node) => void;
  deleteNode: (nodeId: string) => void;
  updateNodeConfig: (nodeId: string, config: Record<string, unknown>) => void;
  updateNodeLabel: (nodeId: string, label: string) => void;
  selectNode: (nodeId: string | null) => void;
  undo: () => void;
  redo: () => void;
  canUndo: () => boolean;
  canRedo: () => boolean;
  reset: () => void;
  markClean: () => void;
}

export const useWorkflowBuilderStore = create<WorkflowBuilderState>((set, get) => ({
  nodes: [],
  edges: [],
  selectedNodeId: null,
  past: [],
  future: [],
  isDirty: false,

  setNodes: (nodes) => set({ nodes, isDirty: true }),
  setEdges: (edges) => set({ edges, isDirty: true }),

  loadGraph: (nodes, edges) => set({ nodes, edges, past: [], future: [], isDirty: false, selectedNodeId: null }),

  commit: () => {
    const { nodes, edges, past } = get();
    set({
      past: [...past.slice(-(MAX_HISTORY - 1)), { nodes, edges }],
      future: [], // any new action invalidates the redo stack
    });
  },

  addNode: (node) => {
    get().commit();
    set((state) => ({ nodes: [...state.nodes, node], isDirty: true }));
  },

  deleteNode: (nodeId) => {
    get().commit();
    set((state) => ({
      nodes: state.nodes.filter((n) => n.id !== nodeId),
      // Also drop edges referencing the removed node, otherwise the saved
      // definition would fail backend validation ("unknown source/target node").
      edges: state.edges.filter((e) => e.source !== nodeId && e.target !== nodeId),
      selectedNodeId: state.selectedNodeId === nodeId ? null : state.selectedNodeId,
      isDirty: true,
    }));
  },

  updateNodeConfig: (nodeId, config) => {
    get().commit();
    set((state) => ({
      nodes: state.nodes.map((n) =>
        n.id === nodeId ? { ...n, data: { ...n.data, config } } : n
      ),
      isDirty: true,
    }));
  },

  updateNodeLabel: (nodeId, label) => {
    get().commit();
    set((state) => ({
      nodes: state.nodes.map((n) => (n.id === nodeId ? { ...n, data: { ...n.data, label } } : n)),
      isDirty: true,
    }));
  },

  selectNode: (selectedNodeId) => set({ selectedNodeId }),

  undo: () => {
    const { past, future, nodes, edges } = get();
    if (past.length === 0) return;
    const previous = past[past.length - 1];
    set({
      past: past.slice(0, -1),
      future: [{ nodes, edges }, ...future].slice(0, MAX_HISTORY),
      nodes: previous.nodes,
      edges: previous.edges,
      isDirty: true,
    });
  },

  redo: () => {
    const { past, future, nodes, edges } = get();
    if (future.length === 0) return;
    const next = future[0];
    set({
      past: [...past, { nodes, edges }].slice(-MAX_HISTORY),
      future: future.slice(1),
      nodes: next.nodes,
      edges: next.edges,
      isDirty: true,
    });
  },

  canUndo: () => get().past.length > 0,
  canRedo: () => get().future.length > 0,

  reset: () => set({ nodes: [], edges: [], past: [], future: [], selectedNodeId: null, isDirty: false }),
  markClean: () => set({ isDirty: false }),
}));
