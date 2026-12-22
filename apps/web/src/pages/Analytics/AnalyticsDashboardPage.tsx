import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell,
} from 'recharts';
import { Layout } from '@/components/Layout/Layout';
import { analyticsService } from '@/services/automationService';

const RANGES: Array<'24h' | '7d' | '30d' | '90d'> = ['24h', '7d', '30d', '90d'];
const PIE_COLORS = ['#10b981', '#ef4444', '#f59e0b', '#6366f1', '#8b5cf6'];

function StatCard({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-4">
      <div className="text-[10px] uppercase tracking-wide text-gray-400">{label}</div>
      <div className="text-2xl font-semibold text-gray-900">{value}</div>
      {hint && <div className="text-[11px] text-gray-500">{hint}</div>}
    </div>
  );
}

export const AnalyticsDashboardPage: React.FC = () => {
  const [range, setRange] = useState<'24h' | '7d' | '30d' | '90d'>('30d');

  const { data, isLoading, error } = useQuery({
    queryKey: ['analytics', range],
    queryFn: () => analyticsService.summary(range),
    refetchInterval: 30000,
  });

  const executionsPerDay = (data?.workflow.executionsPerDay ?? []).map((r) => ({
    day: new Date(r.day).toLocaleDateString(),
    count: r.count,
  }));

  const statusPie = Object.entries(data?.workflow.statusCounts ?? {}).map(([name, value]) => ({ name, value }));

  const aiUsage = data
    ? [
        { name: 'Search', value: data.aiUsage.searchQueries },
        { name: 'Chat', value: data.aiUsage.chatMessages },
        { name: 'Agents', value: data.aiUsage.agentMessages },
      ]
    : [];

  return (
    <Layout>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-gray-900">Analytics Dashboard</h1>
            <p className="text-sm text-gray-500">Workflow, task, approval, notification, and AI usage metrics.</p>
          </div>
          <div className="flex gap-1">
            {RANGES.map((r) => (
              <button
                key={r}
                onClick={() => setRange(r)}
                className={`rounded px-3 py-1 text-xs font-medium ${
                  range === r ? 'bg-primary-600 text-white' : 'border border-gray-300 text-gray-600 hover:bg-gray-50'
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>

        {isLoading && <div className="text-sm text-gray-400">Loading analytics...</div>}
        {error && (
          <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            Failed to load analytics.
          </div>
        )}

        {data && (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <StatCard
                label="Executions"
                value={data.workflow.total}
                hint={`${data.workflow.failed} failed`}
              />
              <StatCard
                label="Success Rate"
                value={data.workflow.successRate != null ? `${Math.round(data.workflow.successRate * 100)}%` : '—'}
              />
              <StatCard
                label="Avg Duration"
                value={data.workflow.averageDurationMs != null ? `${Math.round(data.workflow.averageDurationMs)}ms` : '—'}
              />
              <StatCard
                label="Task Completion"
                value={data.tasks.completionRate != null ? `${Math.round(data.tasks.completionRate * 100)}%` : '—'}
                hint={`${data.tasks.completed}/${data.tasks.total} tasks`}
              />
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-lg border border-gray-200 bg-white p-4">
                <h3 className="mb-3 text-sm font-semibold text-gray-800">Executions Per Day</h3>
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={executionsPerDay}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f3f4f6" />
                    <XAxis dataKey="day" fontSize={10} />
                    <YAxis fontSize={10} allowDecimals={false} />
                    <Tooltip />
                    <Line type="monotone" dataKey="count" stroke="#6366f1" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <div className="rounded-lg border border-gray-200 bg-white p-4">
                <h3 className="mb-3 text-sm font-semibold text-gray-800">Execution Status Breakdown</h3>
                <ResponsiveContainer width="100%" height={220}>
                  <PieChart>
                    <Pie data={statusPie} dataKey="value" nameKey="name" outerRadius={80} label>
                      {statusPie.map((_, i) => (
                        <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <div className="rounded-lg border border-gray-200 bg-white p-4">
                <h3 className="mb-3 text-sm font-semibold text-gray-800">AI Usage (Phase 3/4 consumption)</h3>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={aiUsage}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f3f4f6" />
                    <XAxis dataKey="name" fontSize={10} />
                    <YAxis fontSize={10} allowDecimals={false} />
                    <Tooltip />
                    <Bar dataKey="value" fill="#a855f7" />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="rounded-lg border border-gray-200 bg-white p-4">
                <h3 className="mb-3 text-sm font-semibold text-gray-800">Approvals & Notifications</h3>
                <dl className="space-y-1 text-xs">
                  <div className="flex justify-between">
                    <dt className="text-gray-500">Approval requests</dt>
                    <dd className="font-medium text-gray-800">{data.approvals.total}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-gray-500">Approval rate</dt>
                    <dd className="font-medium text-gray-800">
                      {data.approvals.approvalRate != null ? `${Math.round(data.approvals.approvalRate * 100)}%` : '—'}
                    </dd>
                  </div>
                  {Object.entries(data.notifications.byChannel).map(([key, value]) => (
                    <div key={key} className="flex justify-between">
                      <dt className="text-gray-500">{key}</dt>
                      <dd className="font-medium text-gray-800">{value}</dd>
                    </div>
                  ))}
                  {Object.entries(data.documents).map(([key, value]) => (
                    <div key={key} className="flex justify-between">
                      <dt className="text-gray-500">Documents: {key}</dt>
                      <dd className="font-medium text-gray-800">{value}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </div>
          </>
        )}
      </div>
    </Layout>
  );
};
