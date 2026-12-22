/** Importing this module registers every action executor with actionExecutorRegistry (side-effect imports). */
import './createTaskAction';
import './assignUserAction';
import './sendNotificationAction';
import './sendEmailAction';
import './sendWebhookAction';
import './generateReportAction';
import './callAiAction';
import './callApiAction';
import './updateDatabaseAction';
import './archiveDocumentAction';
import './approvalAction';

export { actionExecutorRegistry } from './actionExecutor';
