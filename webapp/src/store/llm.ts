import { create } from "zustand";
import { API_BASE } from "../lib/api";

const DEFAULT_MODEL = "llama3.2:3b";
// Holds only a model the user picked. The old key "llm_model" also got automatic picks.
const CHOICE_KEY = "llm_model_choice";

interface LlmState {
  providerOk: boolean | null;
  models: string[];
  selectedModel: string;
  discover: () => Promise<void>;
  setModel: (model: string) => void;
}

export const useLlmStore = create<LlmState>((set, get) => ({
  providerOk: null,
  models: [],
  selectedModel: (() => {
    try {
      return localStorage.getItem(CHOICE_KEY) || "";
    } catch {
      return "";
    }
  })(),
  discover: async () => {
    try {
      const r = await fetch(`${API_BASE}/api/llm/providers`);
      const d = await r.json();
      const providers = d.providers || d;
      const list: string[] = [];
      if (Array.isArray(providers))
        for (const p of providers) if (p.models) list.push(...p.models);
      const saved = get().selectedModel;
      const next =
        [saved, DEFAULT_MODEL].find((m) => list.includes(m)) ?? list[0] ?? "";
      set({ providerOk: list.length > 0, models: list, selectedModel: next });
    } catch {
      set({ providerOk: false });
    }
  },
  setModel: (model) => {
    localStorage.setItem(CHOICE_KEY, model);
    set({ selectedModel: model });
  },
}));
