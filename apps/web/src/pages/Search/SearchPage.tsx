import React, { useCallback } from 'react';
import { Link } from 'react-router-dom';
import { Layout } from '@/components/Layout/Layout';
import { SearchBar } from '@/components/Search/SearchBar';
import { FiltersSidebar } from '@/components/Search/FiltersSidebar';
import { SearchResultCard } from '@/components/Search/SearchResultCard';
import { DocumentPreviewPanel } from '@/components/Search/DocumentPreviewPanel';
import { useSearchStore } from '@/stores/searchStore';
import { searchService, SearchResultItem } from '@/services/searchService';

export const SearchPage: React.FC = () => {
  const {
    mode,
    filters,
    results,
    totalResults,
    latencyMs,
    isSearching,
    error,
    selectedResult,
    setResults,
    setSearching,
    setError,
    selectResult,
    addRecentQuery,
  } = useSearchStore();

  const runSearch = useCallback(
    async (query: string) => {
      setSearching(true);
      setError(null);

      try {
        const response = await searchService.search({
          query,
          mode,
          filters: Object.keys(filters).length > 0 ? filters : undefined,
        });
        setResults(response.results, response.total_results, response.latency_ms);
        addRecentQuery(query);
      } catch (err: any) {
        const detail = err?.response?.data?.detail || 'Search failed. Please try again.';
        setError(detail);
      } finally {
        setSearching(false);
      }
    },
    [mode, filters, setResults, setSearching, setError, addRecentQuery]
  );

  const handlePreview = (result: SearchResultItem) => {
    selectResult(result);
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">Enterprise Search</h1>
            <p className="text-gray-600 mt-1">
              Search across all documents using semantic and keyword search
            </p>
          </div>
          <Link
            to="/chat"
            className="text-sm text-primary-600 hover:text-primary-700 font-medium flex items-center gap-1"
          >
            Ask AI Assistant instead
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14 5l7 7m0 0l-7 7m7-7H3" />
            </svg>
          </Link>
        </div>

        <div className="bg-white rounded-lg border border-gray-200 p-4">
          <SearchBar onSearch={runSearch} isSearching={isSearching} />
        </div>

        <div className="flex flex-col lg:flex-row gap-6">
          <FiltersSidebar />

          <div className="flex-1 space-y-4">
            {error && (
              <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">
                {error}
              </div>
            )}

            {isSearching && (
              <div className="bg-white rounded-lg border border-gray-200 p-12 text-center">
                <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-primary-600 mx-auto" />
                <p className="text-gray-600 mt-4">Searching knowledge base...</p>
              </div>
            )}

            {!isSearching && !error && results.length === 0 && (
              <div className="bg-white rounded-lg border border-gray-200 p-12 text-center">
                <svg className="w-14 h-14 text-gray-300 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                </svg>
                <p className="text-gray-600 mt-4">Enter a query above to search your knowledge base</p>
              </div>
            )}

            {!isSearching && results.length > 0 && (
              <>
                <div className="flex items-center justify-between text-sm text-gray-500">
                  <span>{totalResults} results</span>
                  {latencyMs !== null && <span>{latencyMs}ms</span>}
                </div>

                <div className="flex flex-col lg:flex-row gap-4">
                  <div className="flex-1 space-y-3">
                    {results.map((result) => (
                      <SearchResultCard key={result.chunk_id} result={result} onPreview={handlePreview} />
                    ))}
                  </div>

                  <DocumentPreviewPanel result={selectedResult} onClose={() => selectResult(null)} />
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </Layout>
  );
};
