/**
 * Shared TypeScript types for the Phase 5 workflow engine.
 *
 * The `definition` JSON stored on WorkflowVersion follows the React Flow
 * graph shape (`{ nodes, edges }`) so the exact same document can be sent to
 * the frontend builder and interpreted by the backend executor without any
 * transformation step.
 */

export type WorkflowNodeType =
  | 'trigger'
  | 'condition:if_else'
  | 'condition:switch'
  | 'condition:and'
  | 'condition:or'
  | 'condition:not'
  | 'action:create_task'
  | 'action:assign_user'
  | 'action:send_notification'
  | 'action:generate_report'
  | 'action:call_ai'
  | 'action:call_api'
  | 'action:update_database'
  | 'action:send_email'
  | 'action:send_webhook'
  | 'action:archive_document'
  | 'approval';

export interface WorkflowNodeData {
  label?: string;
  config?: Record<string, unknown>;
}

export interface WorkflowNode {
  id: string;
  type: WorkflowNodeType;
  position: { x: number; y: number };
  data: WorkflowNodeData;
}

export interface WorkflowEdge {
  id: string;
  source: string;
  target: string;
  /** For condition nodes with multiple outcomes (if/else, switch cases). */
  sourceHandle?: string;
}

export interface WorkflowDefinition {
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
}

/** Execution context threaded through the workflow engine as it walks nodes. */
export interface ExecutionContext {
  organizationId: string;
  executionId: string;
  triggerPayload: Record<string, unknown>;
  /** Accumulated output of each executed node, keyed by nodeId, available to downstream nodes via {{node.<id>.field}}. */
  nodeOutputs: Record<string, unknown>;
  /** The acting user's access token, needed for authenticated calls to apps/ai. */
  accessToken?: string;
  triggeredById?: string;
}

export interface NodeExecutionResult {
  output: Record<string, unknown> | null;
  /** For condition nodes: which outgoing sourceHandle/edge to follow next. */
  nextHandle?: string;
  error?: string;
}
