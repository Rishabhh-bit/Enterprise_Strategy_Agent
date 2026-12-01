export type ThemeChoice = 'system' | 'light' | 'dark';

const STORAGE_KEY = 'esa_theme';

export function getStoredTheme(): ThemeChoice {
  const val = localStorage.getItem(STORAGE_KEY);
  if (val === 'light' || val === 'dark' || val === 'system') return val;
  return 'system';
}

export function applyTheme(choice: ThemeChoice): void {
  const root = document.documentElement;
  if (choice === 'system') {
    root.removeAttribute('data-theme');
  } else {
    root.setAttribute('data-theme', choice);
  }
  localStorage.setItem(STORAGE_KEY, choice);
}
