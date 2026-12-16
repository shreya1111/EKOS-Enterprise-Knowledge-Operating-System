import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Layout } from '@/components/Layout/Layout';
import { workflowService, Workflow } from '@/services/workflowService';

const STATUS_STYLES: Record<string, string> = {
  DRAFT: 'bg-yellow-100 text-yellow-700',
  PUBLISHED: 'bg-green-100 text-green-700',
  ARCHIVED: 'bg-gray-100 text-gray-600',
};

export const WorkflowListPage: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [showTemplates, setShowTemplates] = useState(false);
  const [newName, setNewName] = useState('');
  const [error, setError] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ['workflows', showTemplates],
    queryFn: () => workflowService.list({ isTemplate: showTemplates, pageSize: 50 }),
  });

  const createMutation = useMutation({
    mutationFn: (name: string) => workflowService.create({ name, isTemplate: showTemplates }),
    onSuccess: (workflow) => {
      queryClient.invalidateQueries({ queryKey: ['workflows'] });
      setNewName('');
      navigate(`/workflows/${workflow.id}/builder`);
    },
    onError: (err: { response?: { data?: { message?: string } } }) =>
      setError(err.response?.data?.message || 'Failed to create workflow'),
  });

  const executeMutation = useMutation({
    mutationFn: (id: string) => workflowService.execute(id),
    onError: (err: { response?: { data?: { message?: string } } }) =>
      setError(err.response?.data?.message || 'Failed to run workflow'),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => workflowService.remove(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['workflows'] }),
  });

  return (
    <Layout>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-gray-900">
              {showTemplates ? 'Workflow Templates' : 'Workflows'}
            </h1>
            <p className="text-sm text-gray-500">
              Build, publish, and run automations that react to enterprise events.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowTemplates(!showTemplates)}
              className="rounded border border-gray-300 px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-50"
            >
              {showTemplates ? 'View Workflows' : 'View Templates'}
            </button>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (newName.trim()) createMutation.mutate(newName.trim());
          }}
          className="flex gap-2"
        >
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder={showTemplates ? 'New template name...' : 'New workflow name...'}
            className="flex-1 max-w-md rounded border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
          <button
            type="submit"
            disabled={createMutation.isPending || !newName.trim()}
            className="rounded bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700 disabled:opacity-50"
          >
            Create
          </button>
        </form>

        {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>}

        <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-4 py-2 text-left font-medium text-gray-500">Name</th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">Status</th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">Version</th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">Updated</th>
                <th className="px-4 py-2 text-right font-medium text-gray-500">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {isLoading && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-gray-400">Loading...</td>
                </tr>
              )}
              {!isLoading && (data?.workflows.length ?? 0) === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-gray-400">
                    No {showTemplates ? 'templates' : 'workflows'} yet. Create one above.
                  </td>
                </tr>
              )}
              {data?.workflows.map((wf: Workflow) => (
                <tr key={wf.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2">
                    <button onClick={() => navigate(`/workflows/${wf.id}/builder`)} className="font-medium text-primary-700 hover:underline">
                      {wf.name}
                    </button>
                    {wf.description && <div className="text-xs text-gray-500">{wf.description}</div>}
                  </td>
                  <td className="px-4 py-2">
                    <span className={`rounded px-2 py-0.5 text-[10px] font-medium ${STATUS_STYLES[wf.status]}`}>
                      {wf.status}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-gray-600">v{wf.currentVersion}</td>
                  <td className="px-4 py-2 text-gray-500">{new Date(wf.updatedAt).toLocaleString()}</td>
                  <td className="px-4 py-2 text-right">
                    <button
                      onClick={() => executeMutation.mutate(wf.id)}
                      disabled={wf.status !== 'PUBLISHED' || executeMutation.isPending}
                      title={wf.status !== 'PUBLISHED' ? 'Publish the workflow before running it' : 'Run now'}
                      className="mr-2 rounded border border-gray-300 px-2 py-1 text-xs disabled:opacity-40"
                    >
                      Run
                    </button>
                    <button
                      onClick={() => deleteMutation.mutate(wf.id)}
                      className="rounded border border-red-200 px-2 py-1 text-xs text-red-600 hover:bg-red-50"
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {executeMutation.isSuccess && (
          <div className="rounded border border-green-200 bg-green-50 px-3 py-2 text-xs text-green-700">
            Execution queued (job {executeMutation.data?.jobId}). Track it in the Execution Monitor.
          </div>
        )}
      </div>
    </Layout>
  );
};
