import { create } from 'zustand';

interface UiState {
  evidenceOpen: boolean;
  activeCitationId: string | null;
  mobileMenuOpen: boolean;
  openEvidence: (citationId: string) => void;
  closeEvidence: () => void;
  setMobileMenuOpen: (open: boolean) => void;
}

export const useUiStore = create<UiState>((set) => ({
  evidenceOpen: false,
  activeCitationId: null,
  mobileMenuOpen: false,
  openEvidence: (citationId) => set({ evidenceOpen: true, activeCitationId: citationId }),
  closeEvidence: () => set({ evidenceOpen: false, activeCitationId: null }),
  setMobileMenuOpen: (open) => set({ mobileMenuOpen: open }),
}));
