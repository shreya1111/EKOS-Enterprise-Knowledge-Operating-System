import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Layout } from '@/components/Layout/Layout';
import { reportService, ReportType, ReportFormat } from '@/services/automationService';

const REPORT_TYPES: ReportType[] = ['WORKFLOW', 'EXECUTION', 'USER', 'DEPARTMENT', 'AI_USAGE', 'COMPLIANCE'];
const FORMATS: ReportFormat[] = ['PDF', 'EXCEL', 'CSV'];

const STATUS_STYLES: Record<string, string> = {
  PENDING: 'bg-gray-100 text-gray-600',
  GENERATING: 'bg-blue-100 text-blue-700',
  COMPLETED: 'bg-green-100 text-green-700',
  FAILED: 'bg-red-100 text-red-700',
};

export const ReportsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [type, setType] = useState<ReportType>('WORKFLOW');
  const [format, setFormat] = useState<ReportFormat>('PDF');
  const [name, setName] = useState('');
  const [range, setRange] = useState('30d');
  const [error, setError] = useState<string | null>(null);

  const { data } = useQuery({
    queryKey: ['reports'],
    queryFn: () => reportService.list({ pageSize: 50 }),
    // Poll so PENDING/GENERATING reports flip to COMPLETED without a manual refresh.
    refetchInterval: 5000,
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      reportService.generate({ type, format, name: name || `${type} Report`, filters: { range } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['reports'] });
      setName('');
      setError(null);
    },
    onError: (err: { response?: { data?: { message?: string } } }) =>
      setError(err.response?.data?.message || 'Failed to queue report'),
  });

  const handleDownload = async (id: string, reportName: string, reportFormat: ReportFormat) => {
    try {
      const blob = await reportService.download(id);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${reportName}.${reportFormat.toLowerCase()}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError('Failed to download report');
    }
  };

  return (
    <Layout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Reports</h1>
          <p className="text-sm text-gray-500">Generate and export workflow, user, AI usage, and compliance reports.</p>
        </div>

        <div className="rounded-lg border border-gray-200 bg-white p-4">
          <h3 className="mb-3 text-sm font-semibold text-gray-800">Generate a Report</h3>
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="mb-1 block text-xs text-gray-600" htmlFor="report-type">Type</label>
              <select
                id="report-type"
                value={type}
                onChange={(e) => setType(e.target.value as ReportType)}
                className="rounded border border-gray-300 px-2 py-1.5 text-sm"
              >
                {REPORT_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-gray-600" htmlFor="report-format">Format</label>
              <select
                id="report-format"
                value={format}
                onChange={(e) => setFormat(e.target.value as ReportFormat)}
                className="rounded border border-gray-300 px-2 py-1.5 text-sm"
              >
                {FORMATS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-gray-600" htmlFor="report-range">Range</label>
              <select
                id="report-range"
                value={range}
                onChange={(e) => setRange(e.target.value)}
                className="rounded border border-gray-300 px-2 py-1.5 text-sm"
              >
                {['24h', '7d', '30d', '90d'].map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </div>
            <div className="flex-1 min-w-[200px]">
              <label className="mb-1 block text-xs text-gray-600" htmlFor="report-name">Name (optional)</label>
              <input
                id="report-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={`${type} Report`}
                className="w-full rounded border border-gray-300 px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary-500"
              />
            </div>
            <button
              onClick={() => generateMutation.mutate()}
              disabled={generateMutation.isPending}
              className="rounded bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700 disabled:opacity-50"
            >
              Generate
            </button>
          </div>
          {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
        </div>

        <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Name</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Type</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Format</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Status</th>
                <th className="px-3 py-2 text-left font-medium text-gray-500">Created</th>
                <th className="px-3 py-2 text-right font-medium text-gray-500"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {(data?.reports.length ?? 0) === 0 && (
                <tr><td colSpan={6} className="px-3 py-6 text-center text-xs text-gray-400">No reports yet.</td></tr>
              )}
              {data?.reports.map((r) => (
                <tr key={r.id}>
                  <td className="px-3 py-2 text-gray-800">{r.name}</td>
                  <td className="px-3 py-2 text-xs text-gray-500">{r.type}</td>
                  <td className="px-3 py-2 text-xs text-gray-500">{r.format}</td>
                  <td className="px-3 py-2">
                    <span className={`rounded px-2 py-0.5 text-[10px] font-medium ${STATUS_STYLES[r.status]}`}>
                      {r.status}
                    </span>
                    {r.errorMessage && <div className="text-[10px] text-red-600">{r.errorMessage}</div>}
                  </td>
                  <td className="px-3 py-2 text-xs text-gray-500">{new Date(r.createdAt).toLocaleString()}</td>
                  <td className="px-3 py-2 text-right">
                    {r.status === 'COMPLETED' && (
                      <button
                        onClick={() => handleDownload(r.id, r.name, r.format)}
                        className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-50"
                      >
                        Download
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </Layout>
  );
};
