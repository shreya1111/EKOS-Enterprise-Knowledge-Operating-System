/**
 * Resolves `{{path.to.value}}` placeholders against the execution context
 * (trigger payload + accumulated node outputs). Used by condition
 * evaluation and by action nodes that need to reference upstream data (e.g.
 * "send an email to {{trigger.uploaderEmail}}").
 */
import { ExecutionContext } from '@/types/workflow';

function getByPath(obj: unknown, path: string): unknown {
  return path.split('.').reduce<unknown>((acc, key) => {
    if (acc === null || acc === undefined || typeof acc !== 'object') return undefined;
    return (acc as Record<string, unknown>)[key];
  }, obj);
}

/** Build the flat resolution root: { trigger: {...}, node: { <nodeId>: {...} } } */
function buildRoot(context: ExecutionContext): Record<string, unknown> {
  return {
    trigger: context.triggerPayload,
    node: context.nodeOutputs,
  };
}

export function resolveValue(value: unknown, context: ExecutionContext): unknown {
  if (typeof value === 'string') {
    const fullMatch = value.match(/^\{\{\s*([\w.]+)\s*\}\}$/);
    if (fullMatch) {
      // Entire string is one placeholder -- preserve the original type (number, object, etc).
      return getByPath(buildRoot(context), fullMatch[1]);
    }
    // Mixed string with embedded placeholders -- always stringify.
    return value.replace(/\{\{\s*([\w.]+)\s*\}\}/g, (_match, path: string) => {
      const resolved = getByPath(buildRoot(context), path);
      return resolved === undefined || resolved === null ? '' : String(resolved);
    });
  }

  if (Array.isArray(value)) {
    return value.map((item) => resolveValue(item, context));
  }

  if (value !== null && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([k, v]) => [k, resolveValue(v, context)])
    );
  }

  return value;
}

/** Resolve every value in a plain config object (shallow+deep via resolveValue). */
export function resolveConfig(
  config: Record<string, unknown> | undefined,
  context: ExecutionContext
): Record<string, unknown> {
  if (!config) return {};
  return resolveValue(config, context) as Record<string, unknown>;
}
