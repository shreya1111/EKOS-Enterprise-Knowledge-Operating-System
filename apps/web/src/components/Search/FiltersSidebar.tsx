import React from 'react';
import { useSearchStore } from '@/stores/searchStore';

const DOCUMENT_TYPES = ['pdf', 'docx', 'xlsx', 'pptx', 'txt', 'image', 'csv'];
const SECURITY_LEVELS = ['public', 'internal', 'confidential', 'restricted'];

/**
 * Enterprise search filters: department, tags, author, document type,
 * security classification, and date range. Values are free-typed
 * comma-separated lists for department/tags/author since Phase 3 does not
 * (yet) expose a distinct facet/aggregation endpoint to populate dropdowns
 * dynamically -- this keeps the filter UI functional without inventing new
 * backend capability beyond what /search already accepts.
 */
export const FiltersSidebar: React.FC = () => {
  const { filters, setFilters, clearFilters } = useSearchStore();

  const parseList = (value: string): string[] | undefined => {
    const items = value
      .split(',')
      .map((v) => v.trim())
      .filter(Boolean);
    return items.length > 0 ? items : undefined;
  };

  const toggleDocumentType = (type: string) => {
    const current = filters.document_type || [];
    const next = current.includes(type)
      ? current.filter((t) => t !== type)
      : [...current, type];
    setFilters({ document_type: next.length > 0 ? next : undefined });
  };

  const toggleSecurityLevel = (level: string) => {
    const current = filters.security_classification || [];
    const next = current.includes(level)
      ? current.filter((l) => l !== level)
      : [...current, level];
    setFilters({ security_classification: next.length > 0 ? next : undefined });
  };

  const hasActiveFilters = Object.values(filters).some((v) =>
    Array.isArray(v) ? v.length > 0 : Boolean(v)
  );

  return (
    <aside className="w-full lg:w-64 space-y-6 bg-white rounded-lg border border-gray-200 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-900">Filters</h3>
        {hasActiveFilters && (
          <button
            onClick={clearFilters}
            className="text-xs text-primary-600 hover:text-primary-700 font-medium"
          >
            Clear all
          </button>
        )}
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
          Department
        </label>
        <input
          type="text"
          placeholder="e.g. HR, Finance"
          defaultValue={filters.department?.join(', ') || ''}
          onBlur={(e) => setFilters({ department: parseList(e.target.value) })}
          className="w-full text-sm border border-gray-300 rounded-md px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary-500"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
          Author
        </label>
        <input
          type="text"
          placeholder="e.g. Jane Doe"
          defaultValue={filters.author?.join(', ') || ''}
          onBlur={(e) => setFilters({ author: parseList(e.target.value) })}
          className="w-full text-sm border border-gray-300 rounded-md px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary-500"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
          Tags
        </label>
        <input
          type="text"
          placeholder="e.g. policy, onboarding"
          defaultValue={filters.tags?.join(', ') || ''}
          onBlur={(e) => setFilters({ tags: parseList(e.target.value) })}
          className="w-full text-sm border border-gray-300 rounded-md px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary-500"
        />
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
          Document Type
        </label>
        <div className="space-y-1.5">
          {DOCUMENT_TYPES.map((type) => (
            <label key={type} className="flex items-center space-x-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={(filters.document_type || []).includes(type)}
                onChange={() => toggleDocumentType(type)}
                className="rounded border-gray-300 text-primary-600 focus:ring-primary-500"
              />
              <span className="uppercase">{type}</span>
            </label>
          ))}
        </div>
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
          Security Level
        </label>
        <div className="space-y-1.5">
          {SECURITY_LEVELS.map((level) => (
            <label key={level} className="flex items-center space-x-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={(filters.security_classification || []).includes(level)}
                onChange={() => toggleSecurityLevel(level)}
                className="rounded border-gray-300 text-primary-600 focus:ring-primary-500"
              />
              <span className="capitalize">{level}</span>
            </label>
          ))}
        </div>
      </div>

      <div>
        <label className="block text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
          Date Range
        </label>
        <div className="space-y-2">
          <input
            type="date"
            defaultValue={filters.date_from?.slice(0, 10) || ''}
            onChange={(e) =>
              setFilters({ date_from: e.target.value ? new Date(e.target.value).toISOString() : undefined })
            }
            className="w-full text-sm border border-gray-300 rounded-md px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
          <input
            type="date"
            defaultValue={filters.date_to?.slice(0, 10) || ''}
            onChange={(e) =>
              setFilters({ date_to: e.target.value ? new Date(e.target.value).toISOString() : undefined })
            }
            className="w-full text-sm border border-gray-300 rounded-md px-3 py-2 focus:outline-none focus:ring-2 focus:ring-primary-500"
          />
        </div>
      </div>
    </aside>
  );
};
