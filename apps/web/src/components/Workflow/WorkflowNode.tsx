import React from 'react';
import { Handle, Position, NodeProps } from 'reactflow';
import { nodeColor, nodeHandles, NODE_CATALOG_BY_TYPE } from './nodeCatalog';

/**
 * Custom React Flow node renderer. Exposes one target handle (top) and one
 * source handle per outgoing branch (bottom), where branch handle ids match
 * the `sourceHandle` values the backend engine looks for when following
 * conditional edges ('true'/'false', switch case handles, 'approved'/'rejected').
 */
export const WorkflowNode: React.FC<NodeProps> = ({ type, data, selected }) => {
  const catalogEntry = NODE_CATALOG_BY_TYPE.get(type ?? '');
  const handles = nodeHandles(type ?? '');
  const color = nodeColor(type ?? '');
  const isTrigger = type === 'trigger';

  return (
    <div
      className={`rounded-lg border-2 bg-white px-3 py-2 shadow-sm min-w-[160px] ${
        selected ? 'border-gray-900' : 'border-gray-200'
      }`}
      style={{ borderLeftColor: color, borderLeftWidth: 5 }}
    >
      {!isTrigger && <Handle type="target" position={Position.Top} className="!bg-gray-400" />}

      <div className="text-[10px] uppercase tracking-wide text-gray-400">{catalogEntry?.category ?? 'Node'}</div>
      <div className="text-sm font-semibold text-gray-900">
        {(data?.label as string) || catalogEntry?.label || type}
      </div>
      {data?.config && Object.keys(data.config as object).length > 0 && (
        <div className="mt-1 text-[10px] text-gray-500">configured</div>
      )}

      {handles.map((handle, index) => (
        <Handle
          key={handle}
          id={handle}
          type="source"
          position={Position.Bottom}
          className="!bg-gray-500"
          style={{ left: `${((index + 1) / (handles.length + 1)) * 100}%` }}
        >
          {handles.length > 1 && (
            <span className="pointer-events-none absolute left-2 top-1 whitespace-nowrap text-[9px] text-gray-500">
              {handle}
            </span>
          )}
        </Handle>
      ))}
    </div>
  );
};

/** Every catalog type maps to the same renderer, differentiated by color/handles. */
export const workflowNodeTypes = Object.fromEntries(
  Array.from(NODE_CATALOG_BY_TYPE.keys()).map((type) => [type, WorkflowNode])
);
