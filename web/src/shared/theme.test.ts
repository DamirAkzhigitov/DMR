import { expect, test } from 'vitest'
import { storedTheme, ThemeName } from './theme'

test('only the stored dark value selects the dark theme', () => {
  expect(storedTheme('dark')).toBe(ThemeName.Dark)
  expect(storedTheme('light')).toBe(ThemeName.Light)
  expect(storedTheme(null)).toBe(ThemeName.Light)
  expect(storedTheme('navy')).toBe(ThemeName.Light)
})
