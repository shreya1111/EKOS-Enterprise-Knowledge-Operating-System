import { create } from 'zustand';
import { SearchMode, MetadataFilters, SearchResultItem } from '@/services/searchService';

interface SearchState {
  query: string;
  mode: SearchMode;
  filters: MetadataFilters;
  results: SearchResultItem[];
  totalResults: number;
  latencyMs: number | null;
  isSearching: boolean;
  error: string | null;
  selectedResult: SearchResultItem | null;
  recentQueries: string[];

  setQuery: (query: string) => void;
  setMode: (mode: SearchMode) => void;
  setFilters: (filters: Partial<MetadataFilters>) => void;
  clearFilters: () => void;
  setResults: (results: SearchResultItem[], totalResults: number, latencyMs: number) => void;
  setSearching: (isSearching: boolean) => void;
  setError: (error: string | null) => void;
  selectResult: (result: SearchResultItem | null) => void;
  addRecentQuery: (query: string) => void;
  reset: () => void;
}

const MAX_RECENT_QUERIES = 10;

export const useSearchStore = create<SearchState>((set) => ({
  query: '',
  mode: 'hybrid',
  filters: {},
  results: [],
  totalResults: 0,
  latencyMs: null,
  isSearching: false,
  error: null,
  selectedResult: null,
  recentQueries: [],

  setQuery: (query) => set({ query }),

  setMode: (mode) => set({ mode }),

  setFilters: (filters) =>
    set((state) => ({ filters: { ...state.filters, ...filters } })),

  clearFilters: () => set({ filters: {} }),

  setResults: (results, totalResults, latencyMs) =>
    set({ results, totalResults, latencyMs, error: null }),

  setSearching: (isSearching) => set({ isSearching }),

  setError: (error) => set({ error, results: [], totalResults: 0 }),

  selectResult: (selectedResult) => set({ selectedResult }),

  addRecentQuery: (query) =>
    set((state) => {
      const trimmed = query.trim();
      if (!trimmed) return state;
      const withoutDup = state.recentQueries.filter((q) => q !== trimmed);
      return { recentQueries: [trimmed, ...withoutDup].slice(0, MAX_RECENT_QUERIES) };
    }),

  reset: () =>
    set({
      query: '',
      results: [],
      totalResults: 0,
      latencyMs: null,
      error: null,
      selectedResult: null,
    }),
}));
