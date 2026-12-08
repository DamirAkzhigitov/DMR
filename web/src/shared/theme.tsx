import { createContext, useContext, useState, type ReactNode } from 'react'

export const themeKey = 'dmr-theme'

export const ThemeName = {
  Light: 'light',
  Dark: 'dark',
} as const

export type ThemeName = (typeof ThemeName)[keyof typeof ThemeName]

export function storedTheme(value: string | null): ThemeName {
  return value === ThemeName.Dark ? ThemeName.Dark : ThemeName.Light
}

export function readTheme(): ThemeName {
  try {
    return storedTheme(localStorage.getItem(themeKey))
  } catch {
    return ThemeName.Light
  }
}

export function writeTheme(theme: ThemeName) {
  document.documentElement.dataset.theme = theme
  try {
    localStorage.setItem(themeKey, theme)
  } catch {
    // Private browsing can reject storage. The attribute still applies for this visit.
  }
}

const ThemeContext = createContext<{ theme: ThemeName; toggleTheme: () => void } | null>(null)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState(() => {
    const stored = readTheme()
    writeTheme(stored)
    return stored
  })

  function toggleTheme() {
    const next = theme === ThemeName.Dark ? ThemeName.Light : ThemeName.Dark
    writeTheme(next)
    setTheme(next)
  }

  return <ThemeContext value={{ theme, toggleTheme }}>{children}</ThemeContext>
}

export function useTheme() {
  const theme = useContext(ThemeContext)
  if (!theme) throw new Error('Theme is unavailable.')
  return theme
}
