import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Layout } from '@/components/Layout/Layout';
import { approvalService, ApprovalStep } from '@/services/automationService';

const STATUS_STYLES: Record<string, string> = {
  PENDING: 'bg-yellow-100 text-yellow-700',
  APPROVED: 'bg-green-100 text-green-700',
  REJECTED: 'bg-red-100 text-red-700',
  EXPIRED: 'bg-gray-100 text-gray-600',
  ESCALATED: 'bg-orange-100 text-orange-700',
};

export const ApprovalCenterPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [comment, setComment] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const { data: pending, isLoading } = useQuery({
    queryKey: ['my-pending-approvals'],
    queryFn: () => approvalService.myPending(),
    refetchInterval: 15000,
  });

  const { data: allRequests } = useQuery({
    queryKey: ['approval-requests'],
    queryFn: () => approvalService.list({ pageSize: 50 }),
  });

  const decideMutation = useMutation({
    mutationFn: ({ stepId, decision, note }: { stepId: string; decision: 'APPROVED' | 'REJECTED'; note?: string }) =>
      approvalService.decide(stepId, decision, note),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['my-pending-approvals'] });
      queryClient.invalidateQueries({ queryKey: ['approval-requests'] });
      setError(null);
    },
    onError: (err: { response?: { data?: { message?: string } } }) =>
      setError(err.response?.data?.message || 'Failed to record decision'),
  });

  return (
    <Layout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Approval Center</h1>
          <p className="text-sm text-gray-500">Decide on approvals assigned to you and review approval history.</p>
        </div>

        {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>}

        <section className="rounded-lg border border-gray-200 bg-white">
          <div className="border-b border-gray-200 px-4 py-2 text-sm font-semibold text-gray-800">
            My Pending Approvals {pending && pending.length > 0 && `(${pending.length})`}
          </div>
          <ul className="divide-y divide-gray-100">
            {isLoading && <li className="px-4 py-4 text-xs text-gray-400">Loading...</li>}
            {!isLoading && (pending?.length ?? 0) === 0 && (
              <li className="px-4 py-6 text-center text-xs text-gray-400">Nothing awaiting your decision.</li>
            )}
            {pending?.map((step: ApprovalStep) => (
              <li key={step.id} className="px-4 py-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex-1">
                    <div className="text-sm font-medium text-gray-900">
                      {step.approvalRequest?.title ?? 'Approval request'}
                    </div>
                    {step.approvalRequest?.description && (
                      <p className="text-xs text-gray-500">{step.approvalRequest.description}</p>
                    )}
                    <div className="mt-1 flex gap-2 text-[10px] text-gray-400">
                      <span>type: {step.approvalRequest?.type}</span>
                      <span>level: {step.level}</span>
                      {step.approvalRequest?.timeoutAt && (
                        <span>due: {new Date(step.approvalRequest.timeoutAt).toLocaleString()}</span>
                      )}
                    </div>
                    <input
                      value={comment[step.id] ?? ''}
                      onChange={(e) => setComment({ ...comment, [step.id]: e.target.value })}
                      placeholder="Optional comment..."
                      className="mt-2 w-full max-w-md rounded border border-gray-300 px-2 py-1 text-xs focus:outline-none focus:ring-2 focus:ring-primary-500"
                    />
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={() => decideMutation.mutate({ stepId: step.id, decision: 'APPROVED', note: comment[step.id] })}
                      disabled={decideMutation.isPending}
                      className="rounded bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-700 disabled:opacity-50"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => decideMutation.mutate({ stepId: step.id, decision: 'REJECTED', note: comment[step.id] })}
                      disabled={decideMutation.isPending}
                      className="rounded border border-red-300 px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-50"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </section>

        <section className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <div className="border-b border-gray-200 px-4 py-2 text-sm font-semibold text-gray-800">
            Approval History (Audit Trail)
          </div>
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Title</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Type</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Status</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Steps</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {(allRequests?.requests.length ?? 0) === 0 && (
                <tr><td colSpan={5} className="px-3 py-6 text-center text-xs text-gray-400">No approval requests yet.</td></tr>
              )}
              {allRequests?.requests.map((req) => (
                <tr key={req.id}>
                  <td className="px-3 py-2 text-gray-800">{req.title}</td>
                  <td className="px-3 py-2 text-xs text-gray-500">{req.type}</td>
                  <td className="px-3 py-2">
                    <span className={`rounded px-2 py-0.5 text-[10px] font-medium ${STATUS_STYLES[req.status]}`}>
                      {req.status}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-xs text-gray-500">
                    {(req.steps ?? []).filter((s) => s.status === 'APPROVED').length}/{(req.steps ?? []).length} approved
                  </td>
                  <td className="px-3 py-2 text-xs text-gray-500">{new Date(req.createdAt).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </Layout>
  );
};
