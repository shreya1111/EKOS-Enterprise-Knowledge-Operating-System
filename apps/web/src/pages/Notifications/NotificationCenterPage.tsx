import React from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Layout } from '@/components/Layout/Layout';
import { notificationService } from '@/services/automationService';

const STATUS_STYLES: Record<string, string> = {
  PENDING: 'bg-gray-100 text-gray-600',
  SENT: 'bg-green-100 text-green-700',
  FAILED: 'bg-red-100 text-red-700',
  RETRYING: 'bg-yellow-100 text-yellow-700',
};

export const NotificationCenterPage: React.FC = () => {
  const queryClient = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ['notifications'],
    queryFn: () => notificationService.list({ pageSize: 50 }),
    refetchInterval: 20000,
  });

  const { data: templates } = useQuery({
    queryKey: ['notification-templates'],
    queryFn: () => notificationService.listTemplates(),
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => notificationService.markRead(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  });

  return (
    <Layout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Notification Center</h1>
          <p className="text-sm text-gray-500">In-app notifications from workflows and approvals.</p>
        </div>

        <section className="rounded-lg border border-gray-200 bg-white">
          <div className="border-b border-gray-200 px-4 py-2 text-sm font-semibold text-gray-800">Notifications</div>
          <ul className="divide-y divide-gray-100">
            {isLoading && <li className="px-4 py-4 text-xs text-gray-400">Loading...</li>}
            {!isLoading && (data?.notifications.length ?? 0) === 0 && (
              <li className="px-4 py-6 text-center text-xs text-gray-400">No notifications.</li>
            )}
            {data?.notifications.map((n) => (
              <li key={n.id} className="flex items-start justify-between gap-3 px-4 py-3">
                <div className="flex-1">
                  {n.subject && <div className="text-sm font-medium text-gray-900">{n.subject}</div>}
                  <p className="text-xs text-gray-600">{n.body}</p>
                  <div className="mt-1 flex items-center gap-2">
                    <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${STATUS_STYLES[n.status]}`}>
                      {n.status}
                    </span>
                    <span className="text-[10px] text-gray-400">{new Date(n.createdAt).toLocaleString()}</span>
                  </div>
                </div>
                {n.status !== 'SENT' && (
                  <button
                    onClick={() => markReadMutation.mutate(n.id)}
                    className="rounded border border-gray-300 px-2 py-1 text-[11px] hover:bg-gray-50"
                  >
                    Mark read
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-lg border border-gray-200 bg-white">
          <div className="border-b border-gray-200 px-4 py-2 text-sm font-semibold text-gray-800">
            Notification Templates
          </div>
          <ul className="divide-y divide-gray-100">
            {(templates?.length ?? 0) === 0 && (
              <li className="px-4 py-4 text-xs text-gray-400">No templates configured.</li>
            )}
            {templates?.map((t) => (
              <li key={t.id} className="px-4 py-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-gray-800">{t.name}</span>
                  <span className="rounded bg-gray-100 px-1.5 py-0.5 text-[10px] text-gray-600">{t.channel}</span>
                </div>
                {t.subject && <div className="text-[11px] text-gray-500">{t.subject}</div>}
                <pre className="mt-1 overflow-x-auto rounded bg-gray-50 p-2 text-[10px] text-gray-600">{t.body}</pre>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </Layout>
  );
};
