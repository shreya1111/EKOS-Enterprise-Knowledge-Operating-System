import React, { useEffect, useState } from 'react';
import type { Node } from 'reactflow';
import { NODE_CATALOG_BY_TYPE } from './nodeCatalog';

interface NodeConfigPanelProps {
  node: Node | null;
  onChangeLabel: (nodeId: string, label: string) => void;
  onChangeConfig: (nodeId: string, config: Record<string, unknown>) => void;
  onDelete: (nodeId: string) => void;
  onClose: () => void;
}

/**
 * Node inspector: edits a node's label and its `config` object.
 *
 * Config is edited as raw JSON rather than a per-node-type generated form.
 * Each of the 16 node types has a materially different config shape (see the
 * backend action executors), and the authoritative validation lives
 * server-side; a JSON editor keeps every field reachable without duplicating
 * 16 schemas in the UI. Invalid JSON is surfaced inline and never committed.
 */
export const NodeConfigPanel: React.FC<NodeConfigPanelProps> = ({
  node,
  onChangeLabel,
  onChangeConfig,
  onDelete,
  onClose,
}) => {
  const [configText, setConfigText] = useState('{}');
  const [jsonError, setJsonError] = useState<string | null>(null);

  useEffect(() => {
    if (node) {
      setConfigText(JSON.stringify((node.data?.config as object) ?? {}, null, 2));
      setJsonError(null);
    }
  }, [node?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!node) return null;

  const catalogEntry = NODE_CATALOG_BY_TYPE.get(node.type ?? '');

  const handleConfigBlur = () => {
    try {
      const parsed = JSON.parse(configText);
      setJsonError(null);
      onChangeConfig(node.id, parsed);
    } catch (error) {
      setJsonError((error as Error).message);
    }
  };

  return (
    <aside className="w-72 shrink-0 overflow-y-auto rounded-lg border border-gray-200 bg-white p-3">
      <div className="mb-3 flex items-start justify-between">
        <div>
          <div className="text-[10px] uppercase tracking-wide text-gray-400">{catalogEntry?.category}</div>
          <h3 className="text-sm font-semibold text-gray-900">{catalogEntry?.label ?? node.type}</h3>
        </div>
        <button onClick={onClose} className="text-gray-400 hover:text-gray-600" aria-label="Close node inspector">
          <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      {catalogEntry && <p className="mb-3 text-xs text-gray-500">{catalogEntry.description}</p>}

      <label className="mb-1 block text-xs font-medium text-gray-700" htmlFor="node-label">
        Label
      </label>
      <input
        id="node-label"
        type="text"
        value={(node.data?.label as string) ?? ''}
        onChange={(e) => onChangeLabel(node.id, e.target.value)}
        className="mb-3 w-full rounded border border-gray-300 px-2 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
      />

      <label className="mb-1 block text-xs font-medium text-gray-700" htmlFor="node-config">
        Config (JSON)
      </label>
      <textarea
        id="node-config"
        value={configText}
        onChange={(e) => setConfigText(e.target.value)}
        onBlur={handleConfigBlur}
        rows={12}
        spellCheck={false}
        className="w-full rounded border border-gray-300 px-2 py-1 font-mono text-[11px] focus:outline-none focus:ring-2 focus:ring-primary-500"
      />
      {jsonError && <p className="mt-1 text-[11px] text-red-600">Invalid JSON: {jsonError}</p>}

      <p className="mt-2 text-[10px] text-gray-400">
        Reference upstream data with {'{{trigger.field}}'} or {'{{node.&lt;nodeId&gt;.field}}'}.
      </p>

      <button
        onClick={() => onDelete(node.id)}
        className="mt-4 w-full rounded border border-red-200 px-2 py-1.5 text-xs text-red-600 hover:bg-red-50"
      >
        Delete node
      </button>
    </aside>
  );
};
