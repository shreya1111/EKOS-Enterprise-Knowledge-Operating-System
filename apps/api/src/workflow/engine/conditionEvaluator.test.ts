/**
 * Unit tests for the condition evaluator — the most logic-dense piece of the
 * Phase 5 workflow engine. Follows the existing vitest pattern (globals, no
 * conftest, colocated next to the implementation, no external services needed).
 */
import { describe, it, expect } from 'vitest';
import {
  evaluateIfElse,
  evaluateSwitch,
  evaluateAnd,
  evaluateOr,
  evaluateNot,
  evaluateCompound,
} from './conditionEvaluator';
import type { ExecutionContext } from '../../types/workflow';

const ctx = (): ExecutionContext => ({
  organizationId: 'org-1',
  executionId: 'exec-1',
  triggerPayload: { uploaderEmail: 'alice@example.com', fileSize: 1024, tags: ['urgent', 'review'] },
  nodeOutputs: { node1: { status: 'completed', score: 0.9 } },
});

describe('evaluateIfElse', () => {
  it('equals – matches exact string', () => {
    const result = evaluateIfElse(
      { field: 'trigger.uploaderEmail', operator: 'equals', value: 'alice@example.com' },
      ctx()
    );
    expect(result).toBe(true);
  });

  it('equals – mismatches', () => {
    const result = evaluateIfElse(
      { field: 'trigger.uploaderEmail', operator: 'equals', value: 'bob@example.com' },
      ctx()
    );
    expect(result).toBe(false);
  });

  it('not_equals', () => {
    expect(
      evaluateIfElse({ field: 'trigger.fileSize', operator: 'not_equals', value: 999 }, ctx())
    ).toBe(true);
  });

  it('greater_than', () => {
    expect(
      evaluateIfElse({ field: 'trigger.fileSize', operator: 'greater_than', value: 512 }, ctx())
    ).toBe(true);
    expect(
      evaluateIfElse({ field: 'trigger.fileSize', operator: 'greater_than', value: 2048 }, ctx())
    ).toBe(false);
  });

  it('less_than', () => {
    expect(
      evaluateIfElse({ field: 'trigger.fileSize', operator: 'less_than', value: 2048 }, ctx())
    ).toBe(true);
  });

  it('greater_or_equal', () => {
    expect(
      evaluateIfElse({ field: 'trigger.fileSize', operator: 'greater_or_equal', value: 1024 }, ctx())
    ).toBe(true);
  });

  it('less_or_equal', () => {
    expect(
      evaluateIfElse({ field: 'trigger.fileSize', operator: 'less_or_equal', value: 1024 }, ctx())
    ).toBe(true);
  });

  it('contains – string', () => {
    expect(
      evaluateIfElse({ field: 'trigger.uploaderEmail', operator: 'contains', value: 'alice' }, ctx())
    ).toBe(true);
    expect(
      evaluateIfElse({ field: 'trigger.uploaderEmail', operator: 'contains', value: 'bob' }, ctx())
    ).toBe(false);
  });

  it('contains – array', () => {
    expect(
      evaluateIfElse({ field: 'trigger.tags', operator: 'contains', value: 'urgent' }, ctx())
    ).toBe(true);
    expect(
      evaluateIfElse({ field: 'trigger.tags', operator: 'contains', value: 'nope' }, ctx())
    ).toBe(false);
  });

  it('exists / not_exists', () => {
    expect(
      evaluateIfElse({ field: 'trigger.uploaderEmail', operator: 'exists' }, ctx())
    ).toBe(true);
    expect(
      evaluateIfElse({ field: 'trigger.missingField', operator: 'not_exists' }, ctx())
    ).toBe(true);
    expect(
      evaluateIfElse({ field: 'trigger.uploaderEmail', operator: 'not_exists' }, ctx())
    ).toBe(false);
  });

  it('can reference node output via node.<id>.<field>', () => {
    expect(
      evaluateIfElse({ field: 'node.node1.status', operator: 'equals', value: 'completed' }, ctx())
    ).toBe(true);
    expect(
      evaluateIfElse({ field: 'node.node1.score', operator: 'greater_than', value: 0.5 }, ctx())
    ).toBe(true);
  });
});

describe('evaluateSwitch', () => {
  it('matches first matching case', () => {
    const handle = evaluateSwitch(
      {
        field: 'trigger.uploaderEmail',
        cases: [{ value: 'alice@example.com', handle: 'alice' }, { value: 'bob@example.com', handle: 'bob' }],
        defaultHandle: 'other',
      },
      ctx()
    );
    expect(handle).toBe('alice');
  });

  it('falls back to defaultHandle when no case matches', () => {
    const handle = evaluateSwitch(
      { field: 'trigger.uploaderEmail', cases: [{ value: 'nobody@example.com', handle: 'nobody' }], defaultHandle: 'other' },
      ctx()
    );
    expect(handle).toBe('other');
  });

  it('returns literal "default" when no defaultHandle and no match', () => {
    const handle = evaluateSwitch({ field: 'trigger.uploaderEmail', cases: [], defaultHandle: undefined }, ctx());
    expect(handle).toBe('default');
  });
});

describe('evaluateAnd / evaluateOr / evaluateNot', () => {
  const trueRule = { field: 'trigger.fileSize', operator: 'greater_than' as const, value: 0 };
  const falseRule = { field: 'trigger.fileSize', operator: 'greater_than' as const, value: 9999 };

  it('AND: all rules must pass', () => {
    expect(evaluateAnd({ rules: [trueRule, trueRule] }, ctx())).toBe(true);
    expect(evaluateAnd({ rules: [trueRule, falseRule] }, ctx())).toBe(false);
    expect(evaluateAnd({ rules: [] }, ctx())).toBe(true); // vacuous truth
  });

  it('OR: at least one rule must pass', () => {
    expect(evaluateOr({ rules: [trueRule, falseRule] }, ctx())).toBe(true);
    expect(evaluateOr({ rules: [falseRule, falseRule] }, ctx())).toBe(false);
    expect(evaluateOr({ rules: [] }, ctx())).toBe(false); // vacuous false
  });

  it('NOT: negates a rule', () => {
    expect(evaluateNot({ rule: trueRule }, ctx())).toBe(false);
    expect(evaluateNot({ rule: falseRule }, ctx())).toBe(true);
  });
});

describe('evaluateCompound (nested conditions)', () => {
  it('nested AND inside OR', () => {
    const config = {
      type: 'or' as const,
      rules: [
        { type: 'if_else' as const, field: 'trigger.fileSize', operator: 'greater_than' as const, value: 9999 }, // false
        {
          type: 'and' as const,
          rules: [
            { type: 'if_else' as const, field: 'trigger.fileSize', operator: 'greater_than' as const, value: 0 }, // true
            { type: 'if_else' as const, field: 'trigger.uploaderEmail', operator: 'contains' as const, value: 'alice' }, // true
          ],
        },
      ],
    };
    expect(evaluateCompound(config, ctx())).toBe(true);
  });

  it('NOT inside AND', () => {
    const config = {
      type: 'and' as const,
      rules: [
        { type: 'if_else' as const, field: 'trigger.fileSize', operator: 'greater_than' as const, value: 0 }, // true
        { type: 'not' as const, rule: { type: 'if_else' as const, field: 'trigger.fileSize', operator: 'greater_than' as const, value: 9999 } }, // NOT false = true
      ],
    };
    expect(evaluateCompound(config, ctx())).toBe(true);
  });
});
