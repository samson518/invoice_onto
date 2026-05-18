import { create } from "zustand"

type ThemeName = "professional" | "dark" | "light"

interface ThemeState {
  theme: ThemeName
  setTheme: (t: ThemeName) => void
}

export const useThemeStore = create<ThemeState>((set) => ({
  theme: "professional",
  setTheme: (t) => set({ theme: t }),
}))
