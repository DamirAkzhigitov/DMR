import { expect, test } from 'vitest'
import { signedTone } from './money'

test('signed amounts use gain and loss only when they are not flat', () => {
  expect(signedTone('1.23456')).toBe('gain')
  expect(signedTone('-1.00000')).toBe('loss')
  expect(signedTone('0.00000')).toBeUndefined()
  expect(signedTone('-0.00000')).toBeUndefined()
})
