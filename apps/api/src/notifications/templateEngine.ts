import Handlebars from 'handlebars';

/**
 * Renders a notification template's `subject`/`body` (Handlebars
 * `{{variable}}` syntax) against a plain variables object. Compiled
 * templates are cached by source string to avoid recompiling on every send.
 */
const compiledCache = new Map<string, Handlebars.TemplateDelegate>();

function getCompiled(source: string): Handlebars.TemplateDelegate {
  let compiled = compiledCache.get(source);
  if (!compiled) {
    compiled = Handlebars.compile(source, { noEscape: true, strict: false });
    compiledCache.set(source, compiled);
  }
  return compiled;
}

export function renderTemplate(source: string, variables: Record<string, unknown>): string {
  return getCompiled(source)(variables);
}
