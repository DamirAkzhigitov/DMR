import { expect, test } from 'vitest'
import { linkFields, readError } from './api'

test('email links read only the expected fragment fields', () => {
  expect(linkFields('#uid=123&token=a%2Bb&email=hidden', ['uid', 'token'])).toEqual({
    uid: '123',
    token: 'a+b',
  })
  expect(linkFields('', ['token'])).toEqual({ token: '' })
})

test('API validation can be reported next to account forms', () => {
  expect(readError({ password: ['Choose a longer password.'] })).toBe('Choose a longer password.')
  expect(readError({ detail: 'Invalid link.' })).toBe('Invalid link.')
  expect(readError(undefined)).toBe('')
})
