import { beforeEach, describe, expect, it, vi } from "vitest";

import { initTheme, theme, toggleTheme } from "./theme";

function system(dark: boolean) {
  vi.stubGlobal("matchMedia", () => ({ matches: dark }));
}

describe("theme", () => {
  beforeEach(() => {
    localStorage.clear();
    system(false);
  });

  it("follows the system setting without a saved choice", () => {
    system(true);
    initTheme();
    expect(theme.value).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.length).toBe(0);
  });

  it("remembers the choice over the system setting", () => {
    initTheme();
    toggleTheme();
    expect(document.documentElement.dataset.theme).toBe("dark");
    initTheme();
    expect(theme.value).toBe("dark");
  });

  it("ignores an unknown saved value", () => {
    localStorage.setItem("retailops-theme", "sepia");
    initTheme();
    expect(theme.value).toBe("light");
  });

  it("still switches when storage is blocked", () => {
    initTheme();
    const blocked = () => {
      throw new DOMException("blocked", "SecurityError");
    };
    vi.stubGlobal("localStorage", { getItem: blocked, setItem: blocked });
    toggleTheme();
    expect(theme.value).toBe("dark");
    initTheme();
    expect(theme.value).toBe("light");
    vi.unstubAllGlobals();
  });
});
