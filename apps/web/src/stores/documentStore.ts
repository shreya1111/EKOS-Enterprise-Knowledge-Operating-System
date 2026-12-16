import { create } from 'zustand';

export interface Document {
  id: string;
  organizationId: string;
  uploadedBy: string;
  filename: string;
  originalFilename: string;
  fileSize: number;
  mimeType: string;
  documentType: string;
  
  title?: string;
  author?: string;
  department?: string;
  language: string;
  keywords?: string[];
  topics?: string[];
  securityClassification: string;
  
  pageCount?: number;
  wordCount?: number;
  characterCount?: number;
  
  processingStatus: string;
  processingError?: string;
  
  ocrRequired: boolean;
  ocrCompleted: boolean;
  ocrConfidence?: number;
  
  totalChunks: number;
  embeddedChunks: number;
  
  createdAt: string;
  updatedAt: string;
}

interface DocumentState {
  documents: Document[];
  selectedDocuments: string[];
  searchQuery: string;
  filters: {
    status?: string;
    type?: string;
    department?: string;
  };
  sortBy: string;
  sortOrder: 'asc' | 'desc';
  setDocuments: (documents: Document[]) => void;
  addDocument: (document: Document) => void;
  updateDocument: (id: string, updates: Partial<Document>) => void;
  removeDocument: (id: string) => void;
  toggleSelection: (id: string) => void;
  selectAll: (ids: string[]) => void;
  clearSelection: () => void;
  setSearchQuery: (query: string) => void;
  setFilters: (filters: Partial<DocumentState['filters']>) => void;
  setSorting: (sortBy: string, sortOrder: 'asc' | 'desc') => void;
}

export const useDocumentStore = create<DocumentState>((set) => ({
  documents: [],
  selectedDocuments: [],
  searchQuery: '',
  filters: {},
  sortBy: 'createdAt',
  sortOrder: 'desc',

  setDocuments: (documents) => set({ documents }),

  addDocument: (document) =>
    set((state) => ({ documents: [document, ...state.documents] })),

  updateDocument: (id, updates) =>
    set((state) => ({
      documents: state.documents.map((doc) =>
        doc.id === id ? { ...doc, ...updates } : doc
      ),
    })),

  removeDocument: (id) =>
    set((state) => ({
      documents: state.documents.filter((doc) => doc.id !== id),
      selectedDocuments: state.selectedDocuments.filter((docId) => docId !== id),
    })),

  toggleSelection: (id) =>
    set((state) => ({
      selectedDocuments: state.selectedDocuments.includes(id)
        ? state.selectedDocuments.filter((docId) => docId !== id)
        : [...state.selectedDocuments, id],
    })),

  selectAll: (ids) => set({ selectedDocuments: ids }),

  clearSelection: () => set({ selectedDocuments: [] }),

  setSearchQuery: (query) => set({ searchQuery: query }),

  setFilters: (filters) =>
    set((state) => ({ filters: { ...state.filters, ...filters } })),

  setSorting: (sortBy, sortOrder) => set({ sortBy, sortOrder }),
}));
