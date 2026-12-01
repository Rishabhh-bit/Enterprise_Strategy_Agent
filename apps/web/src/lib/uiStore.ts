import { create } from 'zustand';
import type { Citation } from '../../../../packages/schema/blocks.ts';

interface UiState {
  evidenceOpen: boolean;
  activeCitationId: string | null;
  citations: Record<string, Citation>;
  triggerElement: HTMLElement | null;
  mobileMenuOpen: boolean;
  registerCitations: (citations: Record<string, Citation>) => void;
  openEvidence: (citationId: string, trigger?: HTMLElement | null) => void;
  closeEvidence: () => void;
  setMobileMenuOpen: (open: boolean) => void;
}

export const useUiStore = create<UiState>((set, get) => ({
  evidenceOpen: false,
  activeCitationId: null,
  citations: {},
  triggerElement: null,
  mobileMenuOpen: false,
  registerCitations: (citations) =>
    set((s) => ({ citations: { ...s.citations, ...citations } })),
  openEvidence: (citationId, trigger = null) =>
    set({ evidenceOpen: true, activeCitationId: citationId, triggerElement: trigger }),
  closeEvidence: () => {
    const trigger = get().triggerElement;
    set({ evidenceOpen: false, activeCitationId: null, triggerElement: null });
    if (trigger && typeof trigger.focus === 'function') {
      requestAnimationFrame(() => trigger.focus());
    }
  },
  setMobileMenuOpen: (open) => set({ mobileMenuOpen: open }),
}));
