import React from 'react';
import { GraphNode, GraphRelationship } from '@/services/graphService';

interface NodeInspectorPanelProps {
  node: GraphNode | null;
  relationships: GraphRelationship[];
  onClose: () => void;
  onRelationshipClick?: (rel: GraphRelationship) => void;
}

export const NodeInspectorPanel: React.FC<NodeInspectorPanelProps> = ({ node, relationships, onClose, onRelationshipClick }) => {
  if (!node) return null;

  return (
    <div className="w-80 bg-white border border-gray-200 rounded-lg p-4 h-fit">
      <div className="flex items-start justify-between mb-3">
        <div>
          <span className="inline-block px-2 py-0.5 text-xs font-medium bg-primary-50 text-primary-700 rounded mb-1">
            {node.label}
          </span>
          <h3 className="font-semibold text-gray-900">{node.name}</h3>
        </div>
        <button onClick={onClose} className="text-gray-400 hover:text-gray-600" aria-label="Close node inspector">
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <dl className="text-xs space-y-1 mb-4">
        <div className="flex justify-between">
          <dt className="text-gray-500">ID</dt>
          <dd className="text-gray-700 font-mono truncate max-w-[180px]" title={node.id}>{node.id}</dd>
        </div>
        {Object.entries(node.attributes || {}).map(([key, value]) => (
          <div key={key} className="flex justify-between">
            <dt className="text-gray-500">{key}</dt>
            <dd className="text-gray-700 truncate max-w-[180px]">{String(value)}</dd>
          </div>
        ))}
      </dl>

      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
        Relationships ({relationships.length})
      </h4>
      <ul className="space-y-1.5 max-h-64 overflow-y-auto">
        {relationships.map((rel) => (
          <li key={rel.id}>
            <button
              onClick={() => onRelationshipClick?.(rel)}
              className="w-full text-left text-xs px-2 py-1.5 rounded hover:bg-gray-50 border border-gray-100"
            >
              <span className="font-medium text-gray-700">{rel.type}</span>
              <span className="text-gray-400 ml-1">
                {rel.source_id === node.id ? '→ outgoing' : '← incoming'}
              </span>
              {typeof rel.confidence === 'number' && (
                <span className="text-gray-400 ml-1">({Math.round(rel.confidence * 100)}%)</span>
              )}
            </button>
          </li>
        ))}
        {relationships.length === 0 && <li className="text-xs text-gray-400">No relationships found.</li>}
      </ul>
    </div>
  );
};
