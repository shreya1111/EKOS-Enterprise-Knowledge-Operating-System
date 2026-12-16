import React from 'react';
import { GraphNode, GraphRelationship } from '@/services/graphService';
import { useForceLayout } from './useForceLayout';

const LABEL_COLORS: Record<string, string> = {
  Organization: '#6366f1', Department: '#8b5cf6', Employee: '#ec4899', Project: '#f59e0b',
  Document: '#10b981', Policy: '#14b8a6', Meeting: '#06b6d4', Task: '#0ea5e9', Contract: '#3b82f6',
  Customer: '#f43f5e', Vendor: '#f97316', Invoice: '#eab308', Asset: '#84cc16', Application: '#22c55e',
  Repository: '#a855f7', API: '#d946ef', Event: '#64748b',
};

interface GraphCanvasProps {
  nodes: GraphNode[];
  relationships: GraphRelationship[];
  width?: number;
  height?: number;
  onNodeClick?: (node: GraphNode) => void;
  onRelationshipClick?: (rel: GraphRelationship) => void;
  selectedNodeId?: string | null;
}

/** Interactive SVG force-directed graph visualization (see useForceLayout for the simulation). */
export const GraphCanvas: React.FC<GraphCanvasProps> = ({
  nodes, relationships, width = 800, height = 500, onNodeClick, onRelationshipClick, selectedNodeId,
}) => {
  const laidOutNodes = useForceLayout(nodes, relationships, width, height);
  const nodeById = new Map(laidOutNodes.map((n) => [n.id, n]));

  if (nodes.length === 0) {
    return (
      <div
        style={{ width, height }}
        className="flex items-center justify-center text-gray-400 text-sm border border-dashed border-gray-300 rounded-lg"
      >
        No graph data to display. Search for an entity to begin exploring.
      </div>
    );
  }

  return (
    <svg width={width} height={height} className="border border-gray-200 rounded-lg bg-white" role="img" aria-label="Knowledge graph visualization">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="#9ca3af" />
        </marker>
      </defs>

      {relationships.map((rel) => {
        const source = nodeById.get(rel.source_id);
        const target = nodeById.get(rel.target_id);
        if (!source || !target) return null;
        const midX = (source.x + target.x) / 2;
        const midY = (source.y + target.y) / 2;

        return (
          <g key={rel.id} className="cursor-pointer" onClick={() => onRelationshipClick?.(rel)}>
            <line
              x1={source.x} y1={source.y} x2={target.x} y2={target.y}
              stroke="#9ca3af" strokeWidth={1.5} markerEnd="url(#arrow)"
            />
            <text x={midX} y={midY - 4} fontSize={9} fill="#6b7280" textAnchor="middle" className="pointer-events-none select-none">
              {rel.type}
            </text>
          </g>
        );
      })}

      {laidOutNodes.map((node) => {
        const isSelected = node.id === selectedNodeId;
        const color = LABEL_COLORS[node.label] || '#6b7280';
        return (
          <g
            key={node.id}
            transform={`translate(${node.x}, ${node.y})`}
            className="cursor-pointer"
            onClick={() => onNodeClick?.(node)}
          >
            <circle r={isSelected ? 22 : 18} fill={color} stroke={isSelected ? '#111827' : 'white'} strokeWidth={isSelected ? 3 : 2} />
            <text y={4} textAnchor="middle" fontSize={11} fill="white" fontWeight={600} className="pointer-events-none select-none">
              {node.name.slice(0, 2).toUpperCase()}
            </text>
            <text y={32} textAnchor="middle" fontSize={10} fill="#374151" className="pointer-events-none select-none">
              {node.name.length > 18 ? `${node.name.slice(0, 18)}...` : node.name}
            </text>
          </g>
        );
      })}
    </svg>
  );
};
