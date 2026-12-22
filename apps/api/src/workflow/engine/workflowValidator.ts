import { WorkflowDefinition } from '@/types/workflow';
import { ValidationError } from '@/utils/errors';

const VALID_NODE_TYPES = new Set([
  'trigger',
  'condition:if_else',
  'condition:switch',
  'condition:and',
  'condition:or',
  'condition:not',
  'action:create_task',
  'action:assign_user',
  'action:send_notification',
  'action:generate_report',
  'action:call_ai',
  'action:call_api',
  'action:update_database',
  'action:send_email',
  'action:send_webhook',
  'action:archive_document',
  'approval',
]);

/**
 * Validates a workflow definition before it can be published:
 *   - exactly one trigger node
 *   - every node has a recognized type
 *   - every edge references existing node ids
 *   - the graph is acyclic (DFS-based cycle detection)
 *   - every node except the trigger is reachable from the trigger
 */
export function validateWorkflowDefinition(definition: WorkflowDefinition): void {
  const errors: string[] = [];

  const triggerNodes = definition.nodes.filter((n) => n.type === 'trigger');
  if (triggerNodes.length !== 1) {
    errors.push(`Workflow must have exactly one trigger node (found ${triggerNodes.length})`);
  }

  const nodeIds = new Set(definition.nodes.map((n) => n.id));

  for (const node of definition.nodes) {
    if (!VALID_NODE_TYPES.has(node.type)) {
      errors.push(`Node '${node.id}' has an unrecognized type: '${node.type}'`);
    }
  }

  for (const edge of definition.edges) {
    if (!nodeIds.has(edge.source)) errors.push(`Edge '${edge.id}' references unknown source node '${edge.source}'`);
    if (!nodeIds.has(edge.target)) errors.push(`Edge '${edge.id}' references unknown target node '${edge.target}'`);
  }

  if (errors.length === 0) {
    const cycleNode = findCycle(definition);
    if (cycleNode) {
      errors.push(`Workflow definition contains a cycle involving node '${cycleNode}'`);
    }

    if (triggerNodes.length === 1) {
      const unreachable = findUnreachableNodes(definition, triggerNodes[0].id);
      if (unreachable.length > 0) {
        errors.push(`Nodes unreachable from the trigger: ${unreachable.join(', ')}`);
      }
    }
  }

  if (errors.length > 0) {
    throw new ValidationError(`Invalid workflow definition: ${errors.join('; ')}`);
  }
}

function findCycle(definition: WorkflowDefinition): string | null {
  const adjacency = new Map<string, string[]>();
  for (const edge of definition.edges) {
    adjacency.set(edge.source, [...(adjacency.get(edge.source) ?? []), edge.target]);
  }

  const WHITE = 0;
  const GRAY = 1;
  const BLACK = 2;
  const color = new Map<string, number>(definition.nodes.map((n) => [n.id, WHITE]));

  function dfs(nodeId: string): string | null {
    color.set(nodeId, GRAY);
    for (const next of adjacency.get(nodeId) ?? []) {
      const nextColor = color.get(next);
      if (nextColor === GRAY) return next; // back edge -> cycle
      if (nextColor === WHITE) {
        const found = dfs(next);
        if (found) return found;
      }
    }
    color.set(nodeId, BLACK);
    return null;
  }

  for (const node of definition.nodes) {
    if (color.get(node.id) === WHITE) {
      const found = dfs(node.id);
      if (found) return found;
    }
  }

  return null;
}

function findUnreachableNodes(definition: WorkflowDefinition, triggerId: string): string[] {
  const adjacency = new Map<string, string[]>();
  for (const edge of definition.edges) {
    adjacency.set(edge.source, [...(adjacency.get(edge.source) ?? []), edge.target]);
  }

  const visited = new Set<string>([triggerId]);
  const queue = [triggerId];
  while (queue.length > 0) {
    const current = queue.shift()!;
    for (const next of adjacency.get(current) ?? []) {
      if (!visited.has(next)) {
        visited.add(next);
        queue.push(next);
      }
    }
  }

  return definition.nodes.filter((n) => !visited.has(n.id)).map((n) => n.id);
}
