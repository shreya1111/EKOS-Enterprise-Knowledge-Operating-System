/**
 * Catalog of every draggable workflow node type, mirroring the backend's
 * VALID_NODE_TYPES allow-list in apps/api/src/workflow/engine/workflowValidator.ts.
 * Keeping these in sync matters: the builder must not let a user create a node
 * type the engine can't execute (publish would fail validation).
 */
export interface NodeCatalogEntry {
  type: string;
  label: string;
  category: 'Trigger' | 'Condition' | 'Action' | 'Approval';
  description: string;
  color: string;
  /** Outgoing handles this node exposes (used for conditional branching). */
  handles: string[];
}

export const NODE_CATALOG: NodeCatalogEntry[] = [
  {
    type: 'trigger',
    label: 'Trigger',
    category: 'Trigger',
    description: 'Entry point. Configure the trigger type on the workflow itself.',
    color: '#6366f1',
    handles: ['out'],
  },
  {
    type: 'condition:if_else',
    label: 'If / Else',
    category: 'Condition',
    description: 'Branch on a single field comparison.',
    color: '#f59e0b',
    handles: ['true', 'false'],
  },
  {
    type: 'condition:switch',
    label: 'Switch',
    category: 'Condition',
    description: 'Branch on multiple possible values of a field.',
    color: '#f59e0b',
    handles: ['default'],
  },
  {
    type: 'condition:and',
    label: 'AND',
    category: 'Condition',
    description: 'All child rules must pass.',
    color: '#f59e0b',
    handles: ['true', 'false'],
  },
  {
    type: 'condition:or',
    label: 'OR',
    category: 'Condition',
    description: 'At least one child rule must pass.',
    color: '#f59e0b',
    handles: ['true', 'false'],
  },
  {
    type: 'condition:not',
    label: 'NOT',
    category: 'Condition',
    description: 'Negates a nested rule.',
    color: '#f59e0b',
    handles: ['true', 'false'],
  },
  { type: 'action:create_task', label: 'Create Task', category: 'Action', description: 'Create a workflow task.', color: '#10b981', handles: ['out'] },
  { type: 'action:assign_user', label: 'Assign User', category: 'Action', description: 'Assign a user to a task.', color: '#10b981', handles: ['out'] },
  { type: 'action:send_notification', label: 'Send Notification', category: 'Action', description: 'Send via any channel.', color: '#10b981', handles: ['out'] },
  { type: 'action:send_email', label: 'Send Email', category: 'Action', description: 'Send an email notification.', color: '#10b981', handles: ['out'] },
  { type: 'action:send_webhook', label: 'Send Webhook', category: 'Action', description: 'POST to an external URL.', color: '#10b981', handles: ['out'] },
  { type: 'action:generate_report', label: 'Generate Report', category: 'Action', description: 'Queue a PDF/Excel/CSV report.', color: '#10b981', handles: ['out'] },
  { type: 'action:call_ai', label: 'Call AI', category: 'Action', description: 'Invoke Phase 3/4 RAG, search, agents, or knowledge graph.', color: '#a855f7', handles: ['out'] },
  { type: 'action:call_api', label: 'Call API', category: 'Action', description: 'Make an arbitrary HTTP request.', color: '#10b981', handles: ['out'] },
  { type: 'action:update_database', label: 'Update Database', category: 'Action', description: 'Update an allow-listed record.', color: '#10b981', handles: ['out'] },
  { type: 'action:archive_document', label: 'Archive Document', category: 'Action', description: 'Archive a document via the AI service.', color: '#10b981', handles: ['out'] },
  {
    type: 'approval',
    label: 'Approval',
    category: 'Approval',
    description: 'Pause until approvers decide. Branches on approved/rejected.',
    color: '#ec4899',
    handles: ['approved', 'rejected'],
  },
];

export const NODE_CATALOG_BY_TYPE = new Map(NODE_CATALOG.map((n) => [n.type, n]));

export function nodeColor(type: string): string {
  return NODE_CATALOG_BY_TYPE.get(type)?.color ?? '#6b7280';
}

export function nodeHandles(type: string): string[] {
  return NODE_CATALOG_BY_TYPE.get(type)?.handles ?? ['out'];
}
