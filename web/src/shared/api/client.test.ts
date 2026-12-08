import { expect, test } from 'vitest'
import { readError } from './client'

test('API validation can be reported next to account forms', () => {
  expect(readError({ password: ['Choose a longer password.'] })).toBe('Choose a longer password.')
  expect(readError({ detail: 'Invalid link.' })).toBe('Invalid link.')
  expect(readError(undefined)).toBe('')
})
