import { Router, Request, Response, NextFunction } from 'express';
import express from 'express';
import { webhookTriggerService } from '@/workflow/automation/triggers/webhookTriggerService';
import { UnauthorizedError } from '@/utils/errors';

const router = Router();

/**
 * Inbound webhook trigger endpoint. Deliberately NOT behind `authenticate`/
 * `requireOrganization` -- external systems firing a webhook cannot obtain
 * a user JWT. Authenticated instead via HMAC-SHA256 signature verification
 * (see webhookTriggerService.verifySignature).
 *
 * Uses its OWN `express.json({ verify })` body parser (rather than the
 * globally mounted one in server.ts) to capture the exact raw request
 * bytes into `req.rawBody` before parsing. HMAC signatures must be computed
 * over the precise bytes the sender transmitted; re-serializing the
 * already-parsed JSON object (`JSON.stringify(req.body)`) would not
 * reliably reproduce the original bytes (key ordering, whitespace,
 * number formatting can all differ), which would make signature
 * verification silently reject legitimate requests.
 */
interface RequestWithRawBody extends Request {
  rawBody?: string;
}

const captureRawBody = express.json({
  verify: (_req, _res, buf) => {
    (_req as RequestWithRawBody).rawBody = buf.toString('utf-8');
  },
});

router.post('/:path', captureRawBody, async (req: RequestWithRawBody, res: Response, next: NextFunction) => {
  try {
    const signature = req.headers['x-webhook-signature'] as string | undefined;
    const rawBody = req.rawBody ?? '';

    if (!webhookTriggerService.verifySignature(rawBody, signature)) {
      throw new UnauthorizedError('Invalid or missing webhook signature');
    }

    const result = await webhookTriggerService.handle(req.params.path, req.body);
    res.status(202).json({ success: true, message: 'Webhook received and workflow execution queued', data: result });
  } catch (error) {
    next(error);
  }
});

export default router;
