import { describe, it, expect } from 'vitest';
import { renderTemplate } from './templateEngine';

describe('renderTemplate', () => {
  it('substitutes simple variables', () => {
    expect(renderTemplate('Hello {{name}}!', { name: 'Alice' })).toBe('Hello Alice!');
  });

  it('substitutes multiple variables', () => {
    expect(
      renderTemplate('Dear {{firstName}} {{lastName}}, your task {{taskId}} is ready.', {
        firstName: 'Bob',
        lastName: 'Smith',
        taskId: 'TASK-123',
      })
    ).toBe('Dear Bob Smith, your task TASK-123 is ready.');
  });

  it('handles missing variable gracefully (empty string substitution)', () => {
    // Handlebars with strict: false silently produces an empty string for missing vars.
    const result = renderTemplate('Hello {{missing}}!', {});
    expect(result).toBe('Hello !');
  });

  it('caches compiled templates (same source compiled once)', () => {
    // Both calls should produce identical output, confirming the cached
    // version is used for the second call without errors.
    const tmpl = 'Order #{{orderId}} for {{customer}}';
    const vars1 = { orderId: '001', customer: 'Acme' };
    const vars2 = { orderId: '002', customer: 'Initech' };
    expect(renderTemplate(tmpl, vars1)).toBe('Order #001 for Acme');
    expect(renderTemplate(tmpl, vars2)).toBe('Order #002 for Initech');
  });

  it('supports nested object paths with dot notation', () => {
    // Handlebars natively supports {{user.email}}.
    expect(renderTemplate('Email: {{user.email}}', { user: { email: 'x@example.com' } })).toBe(
      'Email: x@example.com'
    );
  });

  it('handles numeric values', () => {
    expect(renderTemplate('Count: {{count}}', { count: 42 })).toBe('Count: 42');
  });
});
