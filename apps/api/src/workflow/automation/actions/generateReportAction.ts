import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { reportService } from '@/services/reportService';
import { ReportFormat, ReportType } from '@prisma/client';

class GenerateReportAction implements ActionExecutor {
  readonly type = 'action:generate_report';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      reportType: ReportType;
      format: ReportFormat;
      name?: string;
      filters?: Record<string, unknown>;
    };

    if (!context.triggeredById) {
      return { output: null, error: 'generate_report requires a resolvable triggeredById (system actor) in the execution context' };
    }

    const report = await reportService.request({
      organizationId: context.organizationId,
      requestedById: context.triggeredById,
      type: config.reportType,
      format: config.format,
      name: config.name ?? `${config.reportType} Report`,
      filters: config.filters,
    });

    return { output: { reportId: report.id, status: report.status } };
  }
}

actionExecutorRegistry.register(new GenerateReportAction());
