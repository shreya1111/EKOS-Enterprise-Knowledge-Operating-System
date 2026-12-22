import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Layout } from '@/components/Layout/Layout';
import { executionService, WorkflowExecution } from '@/services/workflowService';

const STATUS_STYLES: Record<string, string> = {
  PENDING: 'bg-gray-100 text-gray-600',
  RUNNING: 'bg-blue-100 text-blue-700',
  COMPLETED: 'bg-green-100 text-green-700',
  FAILED: 'bg-red-100 text-red-700',
  CANCELLED: 'bg-yellow-100 text-yellow-700',
};

export const ExecutionMonitorPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Poll so in-flight executions/queue depth update live without websockets.
  const { data: executionsData } = useQuery({
    queryKey: ['executions'],
    queryFn: () => executionService.list({ pageSize: 50 }),
    refetchInterval: 5000,
  });

  const { data: queueData } = useQuery({
    queryKey: ['queue-stats'],
    queryFn: () => executionService.queueStats(),
    refetchInterval: 5000,
  });

  const { data: failedJobs } = useQuery({
    queryKey: ['failed-jobs'],
    queryFn: () => executionService.failedJobs(),
    refetchInterval: 15000,
  });

  const { data: detail } = useQuery({
    queryKey: ['execution', selectedId],
    queryFn: () => executionService.getById(selectedId as string),
    enabled: !!selectedId,
    refetchInterval: selectedId ? 5000 : false,
  });

  const retryMutation = useMutation({
    mutationFn: (jobId: string) => executionService.retryJob(jobId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['failed-jobs'] });
      queryClient.invalidateQueries({ queryKey: ['queue-stats'] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => executionService.cancel(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['executions'] }),
  });

  const counts = queueData?.counts;

  return (
    <Layout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Execution Monitor</h1>
          <p className="text-sm text-gray-500">Live workflow executions, job queue depth, and the dead letter queue.</p>
        </div>

        {/* Job Queue stats */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {counts &&
            (['active', 'waiting', 'completed', 'failed', 'delayed', 'paused'] as const).map((key) => (
              <div key={key} className="rounded-lg border border-gray-200 bg-white p-3">
                <div className="text-[10px] uppercase tracking-wide text-gray-400">{key}</div>
                <div className="text-lg font-semibold text-gray-900">{counts[key] ?? 0}</div>
              </div>
            ))}
        </div>

        <div className="flex flex-col gap-4 lg:flex-row">
          {/* Executions table */}
          <div className="flex-1 overflow-hidden rounded-lg border border-gray-200 bg-white">
            <div className="border-b border-gray-200 px-4 py-2 text-sm font-semibold text-gray-800">Executions</div>
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-3 py-2 text-left font-medium text-gray-500">Workflow</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-500">Status</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-500">Trigger</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-500">Duration</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-500"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {(executionsData?.executions.length ?? 0) === 0 && (
                  <tr><td colSpan={5} className="px-3 py-6 text-center text-gray-400">No executions yet.</td></tr>
                )}
                {executionsData?.executions.map((ex: WorkflowExecution) => (
                  <tr key={ex.id} className={`hover:bg-gray-50 ${selectedId === ex.id ? 'bg-primary-50' : ''}`}>
                    <td className="px-3 py-2">
                      <button onClick={() => setSelectedId(ex.id)} className="text-primary-700 hover:underline">
                        {ex.workflow?.name ?? ex.workflowId.slice(0, 8)}
                      </button>
                    </td>
                    <td className="px-3 py-2">
                      <span className={`rounded px-2 py-0.5 text-[10px] font-medium ${STATUS_STYLES[ex.status]}`}>{ex.status}</span>
                    </td>
                    <td className="px-3 py-2 text-xs text-gray-500">{ex.triggerType}</td>
                    <td className="px-3 py-2 text-xs text-gray-500">{ex.durationMs != null ? `${ex.durationMs}ms` : '—'}</td>
                    <td className="px-3 py-2 text-right">
                      {(ex.status === 'RUNNING' || ex.status === 'PENDING') && (
                        <button
                          onClick={() => cancelMutation.mutate(ex.id)}
                          className="rounded border border-gray-300 px-2 py-0.5 text-[11px]"
                        >
                          Cancel
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Step detail */}
          {detail && (
            <div className="w-full rounded-lg border border-gray-200 bg-white p-3 lg:w-96">
              <h3 className="mb-2 text-sm font-semibold text-gray-800">Execution Steps</h3>
              {detail.error && <p className="mb-2 rounded bg-red-50 px-2 py-1 text-xs text-red-700">{detail.error}</p>}
              <ul className="space-y-2">
                {(detail.steps ?? []).map((step) => (
                  <li key={step.id} className="rounded border border-gray-100 p-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-gray-800">{step.label || step.nodeType}</span>
                      <span className={`rounded px-1.5 py-0.5 text-[10px] ${STATUS_STYLES[step.status] ?? 'bg-gray-100 text-gray-600'}`}>
                        {step.status}
                      </span>
                    </div>
                    <div className="text-[10px] text-gray-400">{step.nodeType} · {step.durationMs ?? 0}ms</div>
                    {step.error && <div className="mt-1 text-[11px] text-red-600">{step.error}</div>}
                  </li>
                ))}
                {(detail.steps ?? []).length === 0 && <li className="text-xs text-gray-400">No steps recorded yet.</li>}
              </ul>
            </div>
          )}
        </div>

        {/* Dead Letter Queue */}
        <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <div className="border-b border-gray-200 px-4 py-2 text-sm font-semibold text-gray-800">
            Dead Letter Queue (failed jobs)
          </div>
          <ul className="divide-y divide-gray-100">
            {(failedJobs?.length ?? 0) === 0 && <li className="px-4 py-4 text-xs text-gray-400">No failed jobs.</li>}
            {failedJobs?.map((job) => (
              <li key={job.id} className="flex items-center justify-between px-4 py-2">
                <div>
                  <div className="text-xs font-mono text-gray-700">job {job.id}</div>
                  <div className="text-[11px] text-red-600">{job.failedReason}</div>
                  <div className="text-[10px] text-gray-400">{job.attemptsMade} attempt(s)</div>
                </div>
                <button
                  onClick={() => retryMutation.mutate(job.id)}
                  className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50"
                >
                  Retry
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Layout>
  );
};
