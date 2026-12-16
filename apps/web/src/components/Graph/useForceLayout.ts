import { useEffect, useRef, useState } from 'react';
import { GraphNode, GraphRelationship } from '@/services/graphService';

export interface LayoutNode extends GraphNode {
  x: number;
  y: number;
  vx: number;
  vy: number;
}

/**
 * Minimal dependency-free force-directed layout (basic physics simulation:
 * spring attraction along edges + pairwise repulsion + centering force).
 *
 * No graph visualization library (d3/cytoscape/vis-network/react-flow) is
 * installed in this project; rather than adding a new heavy dependency for
 * a single explorer view, this implements a small self-contained simulation
 * suitable for the tens-to-low-hundreds of nodes typical of a knowledge
 * graph neighborhood/subgraph view. For very large graphs, pagination/hop
 * limits (already enforced server-side via GRAPH_SEARCH_MAX_LIMIT /
 * GRAPH_MAX_HOPS) keep node counts within what this simulation handles well.
 */
export function useForceLayout(
  nodes: GraphNode[],
  relationships: GraphRelationship[],
  width: number,
  height: number
): LayoutNode[] {
  const [positions, setPositions] = useState<LayoutNode[]>([]);
  const positionsRef = useRef<Map<string, LayoutNode>>(new Map());

  useEffect(() => {
    const existing = positionsRef.current;
    const next: LayoutNode[] = nodes.map((n) => {
      const prev = existing.get(n.id);
      return prev
        ? { ...n, x: prev.x, y: prev.y, vx: prev.vx, vy: prev.vy }
        : { ...n, x: width / 2 + (Math.random() - 0.5) * 100, y: height / 2 + (Math.random() - 0.5) * 100, vx: 0, vy: 0 };
    });

    const nodeMap = new Map(next.map((n) => [n.id, n]));
    const edges = relationships
      .map((r) => ({ source: nodeMap.get(r.source_id), target: nodeMap.get(r.target_id) }))
      .filter((e): e is { source: LayoutNode; target: LayoutNode } => !!e.source && !!e.target);

    const REPULSION = 3000;
    const SPRING_LENGTH = 120;
    const SPRING_STRENGTH = 0.02;
    const CENTER_STRENGTH = 0.01;
    const DAMPING = 0.85;
    const ITERATIONS = 150;

    for (let iter = 0; iter < ITERATIONS; iter++) {
      // Repulsion between all pairs
      for (let i = 0; i < next.length; i++) {
        for (let j = i + 1; j < next.length; j++) {
          const a = next[i];
          const b = next[j];
          const dx = a.x - b.x;
          const dy = a.y - b.y;
          let distSq = dx * dx + dy * dy;
          if (distSq < 1) distSq = 1;
          const dist = Math.sqrt(distSq);
          const force = REPULSION / distSq;
          const fx = (dx / dist) * force;
          const fy = (dy / dist) * force;
          a.vx += fx;
          a.vy += fy;
          b.vx -= fx;
          b.vy -= fy;
        }
      }

      // Spring attraction along edges
      for (const edge of edges) {
        const dx = edge.target.x - edge.source.x;
        const dy = edge.target.y - edge.source.y;
        const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
        const force = (dist - SPRING_LENGTH) * SPRING_STRENGTH;
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        edge.source.vx += fx;
        edge.source.vy += fy;
        edge.target.vx -= fx;
        edge.target.vy -= fy;
      }

      // Centering + integrate
      for (const n of next) {
        n.vx += (width / 2 - n.x) * CENTER_STRENGTH;
        n.vy += (height / 2 - n.y) * CENTER_STRENGTH;
        n.vx *= DAMPING;
        n.vy *= DAMPING;
        n.x += n.vx;
        n.y += n.vy;
        n.x = Math.max(30, Math.min(width - 30, n.x));
        n.y = Math.max(30, Math.min(height - 30, n.y));
      }
    }

    positionsRef.current = nodeMap;
    setPositions(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, relationships, width, height]);

  return positions;
}
