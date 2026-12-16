import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  ReactFlowProvider,
  addEdge,
  applyNodeChanges,
  applyEdgeChanges,
  type Connection,
  type Edge,
  type Node,
  type NodeChange,
  type EdgeChange,
  type ReactFlowInstance,
} from 'reactflow';
import 'reactflow/dist/style.css';
import { Layout } from '@/components/Layout/Layout';
import { NodePalette } from '@/components/Workflow/NodePalette';
import { NodeConfigPanel } from '@/components/Workflow/NodeConfigPanel';
import { workflowNodeTypes } from '@/components/Workflow/WorkflowNode';
import { autoLayout } from '@/components/Workflow/autoLayout';
import { NodeCatalogEntry } from '@/components/Workflow/nodeCatalog';
import { useWorkflowBuilderStore } from '@/stores/workflowBuilderStore';
import { workflowService } from '@/services/workflowService';

let nodeIdCounter = 0;
const nextNodeId = (type: string) => `${type.replace(/[:.]/g, '_')}_${Date.now()}_${nodeIdCounter++}`;

const WorkflowBuilderInner: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const {
    nodes, edges, selectedNodeId, isDirty,
    setNodes, setEdges, loadGraph, commit, addNode, deleteNode,
    updateNodeConfig, updateNodeLabel, selectNode, undo, redo, canUndo, canRedo, markClean,
  } = useWorkflowBuilderStore();

  const [workflowName, setWorkflowName] = useState('');
  const [status, setStatus] = useState<string>('DRAFT');
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const reactFlowWrapper = useRef<HTMLDivElement>(null);
  const [rfInstance, setRfInstance] = useState<ReactFlowInstance | null>(null);

  useEffect(() => {
    if (!id) return;
    workflowService
      .getById(id)
      .then((workflow) => {
        setWorkflowName(workflow.name);
        setStatus(workflow.status);
        const current = workflow.versions?.find((v) => v.version === workflow.currentVersion) ?? workflow.versions?.[0];
        const definition = current?.definition ?? { nodes: [], edges: [] };
        loadGraph(definition.nodes as unknown as Node[], definition.edges as unknown as Edge[]);
      })
      .catch((err) => setError(err?.response?.data?.message || 'Failed to load workflow'));
  }, [id, loadGraph]);

  const onNodesChange = useCallback(
    (changes: NodeChange[]) => setNodes(applyNodeChanges(changes, nodes)),
    [nodes, setNodes]
  );

  const onEdgesChange = useCallback(
    (changes: EdgeChange[]) => setEdges(applyEdgeChanges(changes, edges)),
    [edges, setEdges]
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      commit();
      setEdges(addEdge({ ...connection, id: `e_${Date.now()}_${nodeIdCounter++}` }, edges));
    },
    [edges, setEdges, commit]
  );

  const handleAddNode = useCallback(
    (entry: NodeCatalogEntry, position?: { x: number; y: number }) => {
      addNode({
        id: nextNodeId(entry.type),
        type: entry.type,
        position: position ?? { x: 80 + Math.random() * 120, y: 80 + Math.random() * 120 },
        data: { label: entry.label, config: {} },
      });
    },
    [addNode]
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const type = event.dataTransfer.getData('application/reactflow-type');
      if (!type || !rfInstance) return;

      const position = rfInstance.screenToFlowPosition({ x: event.clientX, y: event.clientY });
      const entry = { type, label: type } as NodeCatalogEntry;
      handleAddNode(entry, position);
    },
    [rfInstance, handleAddNode]
  );

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
  }, []);

  const handleAutoLayout = () => {
    commit();
    setNodes(autoLayout(nodes, edges));
  };

  const handleSave = async () => {
    if (!id) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      await workflowService.update(id, {
        name: workflowName,
        definition: {
          nodes: nodes as never,
          edges: edges as never,
        },
      });
      markClean();
      setMessage('Saved as a new draft version.');
    } catch (err: unknown) {
      const e = err as { response?: { data?: { message?: string } } };
      setError(e.response?.data?.message || 'Failed to save workflow');
    } finally {
      setSaving(false);
    }
  };

  const handlePublish = async () => {
    if (!id) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      // Save first so the newest graph is the version being published.
      await workflowService.update(id, { definition: { nodes: nodes as never, edges: edges as never } });
      const published = await workflowService.publish(id);
      setStatus(published.status);
      markClean();
      setMessage('Workflow published and is now live.');
    } catch (err: unknown) {
      const e = err as { response?: { data?: { message?: string } } };
      // Backend validation errors (cycles, unreachable nodes, missing trigger)
      // surface here with an actionable message.
      setError(e.response?.data?.message || 'Failed to publish workflow');
    } finally {
      setSaving(false);
    }
  };

  const selectedNode = nodes.find((n) => n.id === selectedNodeId) ?? null;

  return (
    <Layout>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={() => navigate('/workflows')} className="text-sm text-gray-500 hover:text-gray-700">
            ← Workflows
          </button>
          <input
            value={workflowName}
            onChange={(e) => setWorkflowName(e.target.value)}
            placeholder="Workflow name"
            className="rounded border border-gray-300 px-2 py-1 text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
          <span className={`rounded px-2 py-0.5 text-[10px] font-medium ${
            status === 'PUBLISHED' ? 'bg-green-100 text-green-700' : status === 'ARCHIVED' ? 'bg-gray-100 text-gray-600' : 'bg-yellow-100 text-yellow-700'
          }`}>
            {status}
          </span>
          {isDirty && <span className="text-[11px] text-amber-600">unsaved changes</span>}

          <div className="ml-auto flex items-center gap-2">
            <button onClick={undo} disabled={!canUndo()} className="rounded border border-gray-300 px-2 py-1 text-xs disabled:opacity-40" title="Undo">
              Undo
            </button>
            <button onClick={redo} disabled={!canRedo()} className="rounded border border-gray-300 px-2 py-1 text-xs disabled:opacity-40" title="Redo">
              Redo
            </button>
            <button onClick={handleAutoLayout} className="rounded border border-gray-300 px-2 py-1 text-xs">
              Auto Layout
            </button>
            <button onClick={handleSave} disabled={saving} className="rounded bg-gray-800 px-3 py-1 text-xs font-medium text-white disabled:opacity-50">
              Save Draft
            </button>
            <button onClick={handlePublish} disabled={saving} className="rounded bg-primary-600 px-3 py-1 text-xs font-medium text-white disabled:opacity-50">
              Publish
            </button>
          </div>
        </div>

        {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>}
        {message && <div className="rounded border border-green-200 bg-green-50 px-3 py-2 text-xs text-green-700">{message}</div>}

        <div className="flex gap-3" style={{ height: 'calc(100vh - 220px)' }}>
          <NodePalette onAddNode={(entry) => handleAddNode(entry)} />

          <div ref={reactFlowWrapper} className="flex-1 rounded-lg border border-gray-200 bg-gray-50">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={workflowNodeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onInit={setRfInstance}
              onDrop={onDrop}
              onDragOver={onDragOver}
              onNodeClick={(_, node) => selectNode(node.id)}
              onPaneClick={() => selectNode(null)}
              fitView
            >
              <Background />
              <Controls />
              <MiniMap />
            </ReactFlow>
          </div>

          {selectedNode && (
            <NodeConfigPanel
              node={selectedNode}
              onChangeLabel={updateNodeLabel}
              onChangeConfig={updateNodeConfig}
              onDelete={deleteNode}
              onClose={() => selectNode(null)}
            />
          )}
        </div>
      </div>
    </Layout>
  );
};

/** ReactFlowProvider is required for screenToFlowPosition / instance hooks. */
export const WorkflowBuilderPage: React.FC = () => (
  <ReactFlowProvider>
    <WorkflowBuilderInner />
  </ReactFlowProvider>
);
