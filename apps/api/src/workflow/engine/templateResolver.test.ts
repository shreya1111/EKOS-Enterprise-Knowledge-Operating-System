import { describe, it, expect } from 'vitest';
import { resolveValue, resolveConfig } from './templateResolver';
import type { ExecutionContext } from '../../types/workflow';

const ctx = (): ExecutionContext => ({
  organizationId: 'org-1',
  executionId: 'exec-1',
  triggerPayload: { uploaderEmail: 'alice@example.com', fileSize: 1024, nested: { key: 'value' } },
  nodeOutputs: { step1: { taskId: 'task-abc' } },
});

describe('resolveValue', () => {
  it('resolves a single placeholder to its original type (number)', () => {
    expect(resolveValue('{{trigger.fileSize}}', ctx())).toBe(1024);
  });

  it('resolves a single placeholder to its original type (string)', () => {
    expect(resolveValue('{{trigger.uploaderEmail}}', ctx())).toBe('alice@example.com');
  });

  it('resolves a mixed string to a string', () => {
    expect(resolveValue('Hello {{trigger.uploaderEmail}}!', ctx())).toBe('Hello alice@example.com!');
  });

  it('resolves nested path', () => {
    expect(resolveValue('{{trigger.nested.key}}', ctx())).toBe('value');
  });

  it('resolves node output', () => {
    expect(resolveValue('{{node.step1.taskId}}', ctx())).toBe('task-abc');
  });

  it('returns empty string for missing path in mixed string', () => {
    expect(resolveValue('foo {{trigger.missing}} bar', ctx())).toBe('foo  bar');
  });

  it('returns undefined for missing path as full placeholder', () => {
    expect(resolveValue('{{trigger.missing}}', ctx())).toBeUndefined();
  });

  it('passes through non-string primitive values unchanged', () => {
    expect(resolveValue(42, ctx())).toBe(42);
    expect(resolveValue(true, ctx())).toBe(true);
    expect(resolveValue(null, ctx())).toBeNull();
  });

  it('recursively resolves object values', () => {
    const result = resolveValue({ to: '{{trigger.uploaderEmail}}', size: '{{trigger.fileSize}}' }, ctx());
    expect(result).toEqual({ to: 'alice@example.com', size: 1024 });
  });

  it('recursively resolves array values', () => {
    const result = resolveValue(['{{trigger.uploaderEmail}}', 99], ctx());
    expect(result).toEqual(['alice@example.com', 99]);
  });
});

describe('resolveConfig', () => {
  it('returns empty object for undefined config', () => {
    expect(resolveConfig(undefined, ctx())).toEqual({});
  });

  it('resolves all values in a flat config', () => {
    const config = { recipientEmail: '{{trigger.uploaderEmail}}', size: '{{trigger.fileSize}}' };
    const resolved = resolveConfig(config, ctx());
    expect(resolved.recipientEmail).toBe('alice@example.com');
    expect(resolved.size).toBe(1024);
  });
});
