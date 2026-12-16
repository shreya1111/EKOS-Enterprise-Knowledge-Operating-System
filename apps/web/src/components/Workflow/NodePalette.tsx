import React from 'react';
import { NODE_CATALOG, NodeCatalogEntry } from './nodeCatalog';

interface NodePaletteProps {
  onAddNode: (entry: NodeCatalogEntry) => void;
}

const CATEGORIES: NodeCatalogEntry['category'][] = ['Trigger', 'Condition', 'Action', 'Approval'];

/**
 * Drag-and-drop palette. Supports both HTML5 drag-and-drop onto the canvas
 * (handled by WorkflowCanvas's onDrop) and a click-to-add fallback for
 * keyboard/assistive-technology users, since native drag-and-drop is not
 * keyboard accessible.
 */
export const NodePalette: React.FC<NodePaletteProps> = ({ onAddNode }) => {
  const handleDragStart = (event: React.DragEvent, entry: NodeCatalogEntry) => {
    event.dataTransfer.setData('application/reactflow-type', entry.type);
    event.dataTransfer.effectAllowed = 'move';
  };

  return (
    <aside className="w-56 shrink-0 overflow-y-auto rounded-lg border border-gray-200 bg-white p-3">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Nodes</h3>

      {CATEGORIES.map((category) => (
        <div key={category} className="mb-3">
          <div className="mb-1 text-[10px] font-medium uppercase text-gray-400">{category}</div>
          <ul className="space-y-1">
            {NODE_CATALOG.filter((n) => n.category === category).map((entry) => (
              <li key={entry.type}>
                <button
                  type="button"
                  draggable
                  onDragStart={(e) => handleDragStart(e, entry)}
                  onClick={() => onAddNode(entry)}
                  title={entry.description}
                  className="w-full cursor-grab rounded border border-gray-200 px-2 py-1.5 text-left text-xs text-gray-700 hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-primary-500"
                  style={{ borderLeftColor: entry.color, borderLeftWidth: 4 }}
                >
                  {entry.label}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}

      <p className="mt-2 text-[10px] text-gray-400">Drag onto the canvas, or click to add.</p>
    </aside>
  );
};
