/**
 * Evaluates workflow condition nodes: IF/ELSE, SWITCH, AND, OR, NOT, and
 * arbitrarily nested combinations thereof (a "condition" config can itself
 * contain child conditions under `rules`/`operand`).
 *
 * Condition config shapes (stored in WorkflowNode.data.config), all
 * resolved against the execution context via templateResolver first:
 *
 *   IF/ELSE:  { field, operator, value }
 *             operators: equals | not_equals | contains | greater_than |
 *                        less_than | greater_or_equal | less_or_equal | exists | not_exists
 *             -> boolean; caller picks the "true"/"false" outgoing edge via sourceHandle.
 *
 *   SWITCH:   { field, cases: [{ value, handle }], defaultHandle }
 *             -> returns the matching case's `handle` (or defaultHandle), used as nextHandle.
 *
 *   AND/OR:   { rules: ConditionConfig[] }        -> boolean, recursively evaluates each rule as IF.
 *   NOT:      { rule: ConditionConfig }            -> boolean negation of a nested rule.
 */
import { ExecutionContext } from '@/types/workflow';
import { resolveValue } from './templateResolver';

export type ComparisonOperator =
  | 'equals'
  | 'not_equals'
  | 'contains'
  | 'greater_than'
  | 'less_than'
  | 'greater_or_equal'
  | 'less_or_equal'
  | 'exists'
  | 'not_exists';

export interface IfElseConfig {
  field: string;
  operator: ComparisonOperator;
  value?: unknown;
}

export interface SwitchCase {
  value: unknown;
  handle: string;
}

export interface SwitchConfig {
  field: string;
  cases: SwitchCase[];
  defaultHandle?: string;
}

export interface AndOrConfig {
  rules: IfElseConfig[];
}

export interface NotConfig {
  rule: IfElseConfig;
}

function compare(actual: unknown, operator: ComparisonOperator, expected: unknown): boolean {
  switch (operator) {
    case 'equals':
      return actual === expected;
    case 'not_equals':
      return actual !== expected;
    case 'contains':
      if (typeof actual === 'string') return actual.includes(String(expected));
      if (Array.isArray(actual)) return actual.includes(expected);
      return false;
    case 'greater_than':
      return Number(actual) > Number(expected);
    case 'less_than':
      return Number(actual) < Number(expected);
    case 'greater_or_equal':
      return Number(actual) >= Number(expected);
    case 'less_or_equal':
      return Number(actual) <= Number(expected);
    case 'exists':
      return actual !== undefined && actual !== null;
    case 'not_exists':
      return actual === undefined || actual === null;
    default:
      return false;
  }
}

function resolveField(field: string, context: ExecutionContext): unknown {
  return resolveValue(`{{${field}}}`, context);
}

export function evaluateIfElse(config: IfElseConfig, context: ExecutionContext): boolean {
  const actual = resolveField(config.field, context);
  const expected = resolveValue(config.value, context);
  return compare(actual, config.operator, expected);
}

export function evaluateSwitch(config: SwitchConfig, context: ExecutionContext): string {
  const actual = resolveField(config.field, context);
  for (const c of config.cases) {
    const expected = resolveValue(c.value, context);
    if (actual === expected) return c.handle;
  }
  return config.defaultHandle ?? 'default';
}

export function evaluateAnd(config: AndOrConfig, context: ExecutionContext): boolean {
  return config.rules.every((rule) => evaluateIfElse(rule, context));
}

export function evaluateOr(config: AndOrConfig, context: ExecutionContext): boolean {
  return config.rules.some((rule) => evaluateIfElse(rule, context));
}

export function evaluateNot(config: NotConfig, context: ExecutionContext): boolean {
  return !evaluateIfElse(config.rule, context);
}

/**
 * Nested conditions: an IF/ELSE rule's `value` may itself be a compound
 * AND/OR/NOT block by using a special `field: "__compound__"` marker, or
 * (simpler, and what the workflow builder actually emits) callers can nest
 * by evaluating an AND/OR config whose `rules` entries are themselves
 * evaluated as IF/ELSE -- arbitrary depth is supported by recursively
 * calling `evaluateCompound` for any rule that has a `type` discriminator
 * instead of an `operator`.
 */
export type CompoundConditionConfig =
  | ({ type: 'if_else' } & IfElseConfig)
  | ({ type: 'and' | 'or' } & { rules: CompoundConditionConfig[] })
  | ({ type: 'not' } & { rule: CompoundConditionConfig });

export function evaluateCompound(config: CompoundConditionConfig, context: ExecutionContext): boolean {
  switch (config.type) {
    case 'if_else':
      return evaluateIfElse(config, context);
    case 'and':
      return config.rules.every((rule) => evaluateCompound(rule, context));
    case 'or':
      return config.rules.some((rule) => evaluateCompound(rule, context));
    case 'not':
      return !evaluateCompound(config.rule, context);
    default:
      return false;
  }
}
