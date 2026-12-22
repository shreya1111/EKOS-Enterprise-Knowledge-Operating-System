import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export type LLMProviderName = 'sambanova';

interface SettingsState {
  provider: LLMProviderName | null; // null => use server-side default (SambaNova)
  model: string | null;
  searchTopK: number;
  rerankEnabled: boolean;
  typingEffectEnabled: boolean;

  setProvider: (provider: LLMProviderName | null) => void;
  setModel: (model: string | null) => void;
  setSearchTopK: (topK: number) => void;
  setRerankEnabled: (enabled: boolean) => void;
  setTypingEffectEnabled: (enabled: boolean) => void;
}

export const useSettingsStore = create<SettingsState>()(
  persist(
    (set) => ({
      provider: null,
      model: null,
      searchTopK: 10,
      rerankEnabled: true,
      typingEffectEnabled: true,

      setProvider: (provider) => set({ provider }),
      setModel: (model) => set({ model }),
      setSearchTopK: (searchTopK) => set({ searchTopK }),
      setRerankEnabled: (rerankEnabled) => set({ rerankEnabled }),
      setTypingEffectEnabled: (typingEffectEnabled) => set({ typingEffectEnabled }),
    }),
    { name: 'ekos-rag-settings' }
  )
);
