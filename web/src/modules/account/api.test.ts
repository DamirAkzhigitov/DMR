import { expect, test } from 'vitest'
import { linkFields } from './api'

test('email links read only the expected fragment fields', () => {
  expect(linkFields('#uid=123&token=a%2Bb&email=hidden', ['uid', 'token'])).toEqual({
    uid: '123',
    token: 'a+b',
  })
  expect(linkFields('', ['token'])).toEqual({ token: '' })
})
