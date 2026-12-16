/**
 * Centralized configuration for Phase 5 (Workflow Automation & Enterprise
 * Analytics). The rest of apps/api reads `process.env.X` directly at each
 * call site (see src/config/redis.ts, src/config/database.ts) with no
 * central schema; this module keeps the same direct-env-access style but
 * groups Phase 5's many new settings in one place since there are
 * significantly more of them (queue, approvals, notifications, reports, AI
 * client) than any single existing module.
 */
export const workflowConfig = {
  queue: {
    redisUrl: process.env.BULLMQ_REDIS_URL || 'redis://localhost:6379/3',
    concurrency: parseInt(process.env.WORKFLOW_QUEUE_CONCURRENCY || '5', 10),
    maxRetries: parseInt(process.env.WORKFLOW_QUEUE_MAX_RETRIES || '3', 10),
    backoffDelayMs: parseInt(process.env.WORKFLOW_QUEUE_BACKOFF_DELAY_MS || '2000', 10),
  },
  aiService: {
    baseUrl: process.env.AI_SERVICE_BASE_URL || 'http://localhost:8000/api/v1',
    timeoutMs: parseInt(process.env.AI_SERVICE_TIMEOUT_MS || '60000', 10),
  },
  approvals: {
    defaultTimeoutHours: parseInt(process.env.APPROVAL_DEFAULT_TIMEOUT_HOURS || '48', 10),
    escalationCheckIntervalMs: parseInt(
      process.env.APPROVAL_ESCALATION_CHECK_INTERVAL_MS || '300000',
      10
    ),
  },
  notifications: {
    maxRetries: parseInt(process.env.NOTIFICATION_MAX_RETRIES || '3', 10),
    retryDelayMs: parseInt(process.env.NOTIFICATION_RETRY_DELAY_MS || '5000', 10),
    emailFromAddress: process.env.EMAIL_FROM_ADDRESS || 'noreply@ekos.local',
    smtp: {
      host: process.env.SMTP_HOST || '',
      port: parseInt(process.env.SMTP_PORT || '587', 10),
      user: process.env.SMTP_USER || '',
      password: process.env.SMTP_PASSWORD || '',
    },
    slackWebhookUrl: process.env.SLACK_WEBHOOK_URL || '',
    teamsWebhookUrl: process.env.TEAMS_WEBHOOK_URL || '',
  },
  reports: {
    storagePath: process.env.REPORTS_STORAGE_PATH || './storage/reports',
  },
  webhookTrigger: {
    secret: process.env.WEBHOOK_TRIGGER_SECRET || '',
  },
};
