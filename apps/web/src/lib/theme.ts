import { ref } from "vue";

export type Theme = "light" | "dark";

const STORAGE_KEY = "retailops-theme";

export const theme = ref<Theme>("light");

function apply(value: Theme) {
  theme.value = value;
  document.documentElement.dataset.theme = value;
}

function savedTheme(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null; // storage is blocked: use the system setting
  }
}

/** Use the saved choice, or else the system setting. */
export function initTheme() {
  const saved = savedTheme();
  if (saved === "light" || saved === "dark") apply(saved);
  else apply(matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}

export function toggleTheme() {
  apply(theme.value === "dark" ? "light" : "dark");
  try {
    localStorage.setItem(STORAGE_KEY, theme.value);
  } catch {
    // storage is blocked: the choice lasts until the page is reloaded
  }
}
