import { ReportType } from '@prisma/client';
import { analyticsService } from '@/analytics/analyticsService';
import { auditLogRepository } from '@/repositories/auditLogRepository';
import { workflowExecutionRepository } from '@/repositories/workflowExecutionRepository';

export interface ReportSection {
  title: string;
  rows: Array<Record<string, unknown>>;
}

export interface ReportData {
  title: string;
  generatedAt: Date;
  sections: ReportSection[];
}

/**
 * Gathers the underlying data for each ReportType, independent of output
 * format (PDF/Excel/CSV) -- the format-specific generators in this folder
 * all consume the same `ReportData` shape.
 */
export const reportDataProvider = {
  async gather(type: ReportType, organizationId: string, filters: Record<string, unknown>): Promise<ReportData> {
    const range = filters.range as '24h' | '7d' | '30d' | '90d' | undefined;

    switch (type) {
      case 'WORKFLOW': {
        const stats = await analyticsService.workflowExecutionStats(organizationId, range);
        return {
          title: 'Workflow Report',
          generatedAt: new Date(),
          sections: [
            {
              title: 'Summary',
              rows: [
                { metric: 'Total Executions', value: stats.total },
                { metric: 'Success Rate', value: stats.successRate ?? 'N/A' },
                { metric: 'Failed', value: stats.failed },
                { metric: 'Average Duration (ms)', value: stats.averageDurationMs ?? 'N/A' },
              ],
            },
            {
              title: 'Executions Per Day',
              rows: stats.executionsPerDay.map((r) => ({ day: r.day, count: r.count })),
            },
          ],
        };
      }

      case 'EXECUTION': {
        const { executions } = await workflowExecutionRepository.findByOrganization(organizationId, {
          page: 1,
          pageSize: 500,
        });
        return {
          title: 'Execution Report',
          generatedAt: new Date(),
          sections: [
            {
              title: 'Recent Executions',
              rows: executions.map((e) => ({
                id: e.id,
                workflowId: e.workflowId,
                status: e.status,
                startedAt: e.startedAt,
                completedAt: e.completedAt,
                durationMs: e.durationMs,
              })),
            },
          ],
        };
      }

      case 'AI_USAGE': {
        const usage = await analyticsService.aiUsageStats(organizationId, range);
        return {
          title: 'AI Usage Report',
          generatedAt: new Date(),
          sections: [
            {
              title: 'Summary',
              rows: [
                { metric: 'Search Queries', value: usage.searchQueries },
                { metric: 'Chat Messages', value: usage.chatMessages },
                { metric: 'Agent Messages', value: usage.agentMessages },
              ],
            },
          ],
        };
      }

      case 'USER': {
        const activity = await analyticsService.userActivityStats(organizationId, range);
        return {
          title: 'User Activity Report',
          generatedAt: new Date(),
          sections: [{ title: 'Activity by User', rows: activity }],
        };
      }

      case 'DEPARTMENT': {
        // Department-level breakdown draws from the same audit log activity
        // grouped by resource/action, since organizational department data
        // is not owned by Phase 5 (no department entity exists in Phase 1-2's
        // schema beyond Team, which is already covered by User Activity).
        const activity = await analyticsService.organizationActivityStats(organizationId, range);
        return {
          title: 'Department / Organization Activity Report',
          generatedAt: new Date(),
          sections: [{ title: 'Activity by Resource', rows: activity }],
        };
      }

      case 'COMPLIANCE': {
        const logs = await auditLogRepository.findByOrganizationId(organizationId, 500);
        return {
          title: 'Compliance Report',
          generatedAt: new Date(),
          sections: [
            {
              title: 'Audit Log',
              rows: logs.map((l) => ({
                action: l.action,
                resource: l.resource,
                resourceId: l.resourceId,
                userId: l.userId,
                createdAt: l.createdAt,
              })),
            },
          ],
        };
      }

      default:
        return { title: 'Report', generatedAt: new Date(), sections: [] };
    }
  },
};
