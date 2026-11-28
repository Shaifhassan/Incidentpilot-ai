import { create } from "zustand";
export type Upload = {
  key: string;
  file: File;
  id?: string;
  status: "ready" | "uploading" | "uploaded" | "failed";
  error?: string;
};
type Draft = { text: string; uploads: Upload[] };
type UI = {
  generation: number;
  drafts: Record<string, Draft>;
  sidebar: boolean;
  theme: string;
  setDraft: (id: string, patch: Partial<Draft>) => void;
  moveDraft: (from: string, to: string) => void;
  clear: () => void;
  toggle: () => void;
  setTheme: (theme: string) => void;
};
export const emptyDraft: Draft = { text: "", uploads: [] };
export const useUI = create<UI>((set) => ({
  generation: 0,
  drafts: {},
  sidebar: window.innerWidth > 760,
  theme: localStorage.getItem("theme") || "system",
  setDraft: (id, patch) =>
    set((s) => ({
      drafts: {
        ...s.drafts,
        [id]: { ...(s.drafts[id] || emptyDraft), ...patch },
      },
    })),
  moveDraft: (from, to) =>
    set((s) => {
      const drafts = { ...s.drafts, [to]: s.drafts[from] || emptyDraft };
      delete drafts[from];
      return { drafts };
    }),
  clear: () => set((s) => ({ drafts: {}, generation: s.generation + 1 })),
  toggle: () => set((s) => ({ sidebar: !s.sidebar })),
  setTheme: (theme) => {
    localStorage.setItem("theme", theme);
    set({ theme });
  },
}));
