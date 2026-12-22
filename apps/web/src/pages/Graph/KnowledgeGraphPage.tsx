import React, { useCallback, useState } from 'react';
import { Layout } from '@/components/Layout/Layout';
import { GraphCanvas } from '@/components/Graph/GraphCanvas';
import { NodeInspectorPanel } from '@/components/Graph/NodeInspectorPanel';
import { useGraphStore } from '@/stores/graphStore';
import { graphService, GraphNode, GraphRelationship } from '@/services/graphService';

export const KnowledgeGraphPage: React.FC = () => {
  const {
    nodes, relationships, selectedNode, searchQuery, isLoading, error,
    setGraphData, mergeGraphData, selectNode, setSearchQuery, setLoading, setError, reset,
  } = useGraphStore();

  const [inspectorRelationships, setInspectorRelationships] = useState<GraphRelationship[]>([]);
  const [stats, setStats] = useState<{ total_nodes: number; total_relationships: number } | null>(null);

  const loadStats = useCallback(async () => {
    try {
      const s = await graphService.stats();
      setStats(s);
    } catch {
      // Non-fatal: stats bar just stays empty.
    }
  }, []);

  React.useEffect(() => {
    loadStats();
  }, [loadStats]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;

    setLoading(true);
    setError(null);
    try {
      const result = await graphService.searchNodes(searchQuery, 25);
      setGraphData(result.nodes, []);
      selectNode(null);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Graph search failed');
    } finally {
      setLoading(false);
    }
  };

  const handleNodeClick = async (node: GraphNode) => {
    selectNode(node);
    setLoading(true);
    try {
      const [lookup, neighborhood] = await Promise.all([
        graphService.entityLookup(node.id),
        graphService.neighbors(node.id, 1, 50),
      ]);
      setInspectorRelationships(lookup.relationships);
      mergeGraphData(neighborhood.nodes, neighborhood.relationships);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to expand node neighborhood');
    } finally {
      setLoading(false);
    }
  };

  const handleRelationshipClick = (rel: GraphRelationship) => {
    // Surface the relationship's endpoints in the inspector by selecting the source node.
    const sourceNode = nodes.find((n) => n.id === rel.source_id);
    if (sourceNode) handleNodeClick(sourceNode);
  };

  return (
    <Layout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Knowledge Graph Explorer</h1>
          <p className="text-sm text-gray-500">
            Search entities and explore relationships across your organization&apos;s knowledge graph.
          </p>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          <form onSubmit={handleSearch} className="flex-1 flex gap-2 max-w-md">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search entities (e.g. a person, project, department)..."
              className="flex-1 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500"
            />
            <button
              type="submit"
              disabled={isLoading}
              className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50"
            >
              Search
            </button>
          </form>

          <button
            onClick={() => { reset(); setInspectorRelationships([]); }}
            className="px-3 py-2 text-sm text-gray-600 border border-gray-300 rounded-lg hover:bg-gray-50"
          >
            Clear
          </button>

          {stats && (
            <div className="text-xs text-gray-500 ml-auto">
              {stats.total_nodes} entities · {stats.total_relationships} relationships in this organization
            </div>
          )}
        </div>

        {error && (
          <div className="px-3 py-2 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700">{error}</div>
        )}

        <div className="flex gap-4 items-start">
          <GraphCanvas
            nodes={nodes}
            relationships={relationships}
            width={800}
            height={520}
            onNodeClick={handleNodeClick}
            onRelationshipClick={handleRelationshipClick}
            selectedNodeId={selectedNode?.id}
          />

          <NodeInspectorPanel
            node={selectedNode}
            relationships={inspectorRelationships}
            onClose={() => selectNode(null)}
            onRelationshipClick={handleRelationshipClick}
          />
        </div>

        <p className="text-xs text-gray-400">
          Click any entity to expand its neighborhood and inspect its relationships. Node colors correspond to entity type.
        </p>
      </div>
    </Layout>
  );
};
