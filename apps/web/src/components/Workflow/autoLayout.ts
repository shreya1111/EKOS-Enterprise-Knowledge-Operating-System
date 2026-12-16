import type { Node, Edge } from 'reactflow';

/**
 * Auto Layout: arranges nodes into left-to-right layers based on their
 * topological depth from the trigger node (BFS longest-path layering), with
 * nodes in the same layer stacked vertically.
 *
 * Implemented directly rather than pulling in dagre/elkjs: the graph is a
 * small DAG (validated acyclic by the backend before publish), so a simple
 * layered assignment produces a clean result without another dependency.
 */
const LAYER_WIDTH = 260;
const ROW_HEIGHT = 120;

export function autoLayout(nodes: Node[], edges: Edge[]): Node[] {
  if (nodes.length === 0) return nodes;

  const outgoing = new Map<string, string[]>();
  const indegree = new Map<string, number>(nodes.map((n) => [n.id, 0]));

  for (const edge of edges) {
    outgoing.set(edge.source, [...(outgoing.get(edge.source) ?? []), edge.target]);
    indegree.set(edge.target, (indegree.get(edge.target) ?? 0) + 1);
  }

  // Depth = longest path from any root, so a node always sits to the right of
  // every one of its predecessors (avoids edges pointing backwards visually).
  const depth = new Map<string, number>(nodes.map((n) => [n.id, 0]));
  const queue = nodes.filter((n) => (indegree.get(n.id) ?? 0) === 0).map((n) => n.id);
  const remainingIndegree = new Map(indegree);

  while (queue.length > 0) {
    const current = queue.shift()!;
    for (const next of outgoing.get(current) ?? []) {
      depth.set(next, Math.max(depth.get(next) ?? 0, (depth.get(current) ?? 0) + 1));
      const left = (remainingIndegree.get(next) ?? 0) - 1;
      remainingIndegree.set(next, left);
      if (left === 0) queue.push(next);
    }
  }

  // Group by layer, then assign vertical slots within each layer.
  const layers = new Map<number, string[]>();
  for (const node of nodes) {
    const d = depth.get(node.id) ?? 0;
    layers.set(d, [...(layers.get(d) ?? []), node.id]);
  }

  const positions = new Map<string, { x: number; y: number }>();
  for (const [layerIndex, nodeIds] of layers.entries()) {
    const layerHeight = (nodeIds.length - 1) * ROW_HEIGHT;
    nodeIds.forEach((nodeId, i) => {
      positions.set(nodeId, {
        x: layerIndex * LAYER_WIDTH,
        y: i * ROW_HEIGHT - layerHeight / 2,
      });
    });
  }

  return nodes.map((node) => ({
    ...node,
    position: positions.get(node.id) ?? node.position,
  }));
}
