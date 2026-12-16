import { create } from 'zustand';

export interface UploadFile {
  id: string;
  file: File;
  progress: number;
  status: 'pending' | 'uploading' | 'processing' | 'completed' | 'failed';
  error?: string;
  documentId?: string;
}

interface UploadState {
  uploads: UploadFile[];
  addUpload: (file: File) => string;
  updateUpload: (id: string, updates: Partial<UploadFile>) => void;
  removeUpload: (id: string) => void;
  clearCompleted: () => void;
  clearAll: () => void;
}

export const useUploadStore = create<UploadState>((set) => ({
  uploads: [],

  addUpload: (file) => {
    const id = `${file.name}-${Date.now()}`;
    set((state) => ({
      uploads: [
        ...state.uploads,
        {
          id,
          file,
          progress: 0,
          status: 'pending',
        },
      ],
    }));
    return id;
  },

  updateUpload: (id, updates) =>
    set((state) => ({
      uploads: state.uploads.map((upload) =>
        upload.id === id ? { ...upload, ...updates } : upload
      ),
    })),

  removeUpload: (id) =>
    set((state) => ({
      uploads: state.uploads.filter((upload) => upload.id !== id),
    })),

  clearCompleted: () =>
    set((state) => ({
      uploads: state.uploads.filter(
        (upload) => upload.status !== 'completed' && upload.status !== 'failed'
      ),
    })),

  clearAll: () => set({ uploads: [] }),
}));
