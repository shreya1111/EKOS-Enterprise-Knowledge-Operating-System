import { describe, it, expect } from 'vitest';
import { validateWorkflowDefinition } from './workflowValidator';
import { ValidationError } from '../../utils/errors';
import type { WorkflowDefinition } from '../../types/workflow';

const minimalValid = (): WorkflowDefinition => ({
  nodes: [
    { id: 'trigger-1', type: 'trigger', position: { x: 0, y: 0 }, data: {} },
    { id: 'action-1', type: 'action:create_task', position: { x: 100, y: 0 }, data: { config: { title: 'Test' } } },
  ],
  edges: [{ id: 'e1', source: 'trigger-1', target: 'action-1' }],
});

describe('validateWorkflowDefinition', () => {
  it('accepts a minimal valid definition', () => {
    expect(() => validateWorkflowDefinition(minimalValid())).not.toThrow();
  });

  it('rejects a definition with no trigger node', () => {
    const def: WorkflowDefinition = {
      nodes: [{ id: 'a', type: 'action:create_task', position: { x: 0, y: 0 }, data: {} }],
      edges: [],
    };
    expect(() => validateWorkflowDefinition(def)).toThrow(ValidationError);
    expect(() => validateWorkflowDefinition(def)).toThrow('exactly one trigger node');
  });

  it('rejects a definition with two trigger nodes', () => {
    const def: WorkflowDefinition = {
      nodes: [
        { id: 't1', type: 'trigger', position: { x: 0, y: 0 }, data: {} },
        { id: 't2', type: 'trigger', position: { x: 100, y: 0 }, data: {} },
      ],
      edges: [],
    };
    expect(() => validateWorkflowDefinition(def)).toThrow(ValidationError);
  });

  it('rejects an unrecognized node type', () => {
    const def: WorkflowDefinition = {
      ...minimalValid(),
      nodes: [
        ...minimalValid().nodes,
        { id: 'bad', type: 'action:unknown_action' as never, position: { x: 0, y: 0 }, data: {} },
      ],
    };
    expect(() => validateWorkflowDefinition(def)).toThrow('unrecognized type');
  });

  it('rejects an edge pointing to a missing node', () => {
    const def: WorkflowDefinition = {
      ...minimalValid(),
      edges: [{ id: 'e1', source: 'trigger-1', target: 'does-not-exist' }],
    };
    expect(() => validateWorkflowDefinition(def)).toThrow('unknown target node');
  });

  it('rejects a cyclic definition', () => {
    const def: WorkflowDefinition = {
      nodes: [
        { id: 'trigger-1', type: 'trigger', position: { x: 0, y: 0 }, data: {} },
        { id: 'a', type: 'action:create_task', position: { x: 100, y: 0 }, data: {} },
        { id: 'b', type: 'action:send_notification', position: { x: 200, y: 0 }, data: {} },
      ],
      edges: [
        { id: 'e1', source: 'trigger-1', target: 'a' },
        { id: 'e2', source: 'a', target: 'b' },
        { id: 'e3', source: 'b', target: 'a' }, // cycle
      ],
    };
    expect(() => validateWorkflowDefinition(def)).toThrow('cycle');
  });

  it('rejects unreachable nodes', () => {
    const def: WorkflowDefinition = {
      nodes: [
        { id: 'trigger-1', type: 'trigger', position: { x: 0, y: 0 }, data: {} },
        { id: 'a', type: 'action:create_task', position: { x: 100, y: 0 }, data: {} },
        { id: 'orphan', type: 'action:send_email', position: { x: 300, y: 0 }, data: {} },
      ],
      edges: [{ id: 'e1', source: 'trigger-1', target: 'a' }],
    };
    expect(() => validateWorkflowDefinition(def)).toThrow('unreachable');
  });

  it('accepts a multi-branch definition (parallel action paths from trigger)', () => {
    const def: WorkflowDefinition = {
      nodes: [
        { id: 'trigger-1', type: 'trigger', position: { x: 0, y: 0 }, data: {} },
        { id: 'a', type: 'action:create_task', position: { x: 100, y: -50 }, data: {} },
        { id: 'b', type: 'action:send_email', position: { x: 100, y: 50 }, data: {} },
      ],
      edges: [
        { id: 'e1', source: 'trigger-1', target: 'a' },
        { id: 'e2', source: 'trigger-1', target: 'b' },
      ],
    };
    expect(() => validateWorkflowDefinition(def)).not.toThrow();
  });
});
