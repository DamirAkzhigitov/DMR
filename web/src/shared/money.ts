export function signedTone(value: string) {
  const body = value.replace(/^-/, '')
  if (/^0+(\.0+)?$/.test(body)) return undefined
  return value.startsWith('-') ? 'loss' : 'gain'
}
