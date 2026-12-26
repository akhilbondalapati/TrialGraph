/** True for absolute http(s) URLs: the only links taken from data that are rendered as links. */
export function isWebUrl(href: string): boolean {
  try {
    const { protocol } = new URL(href)
    return protocol === 'https:' || protocol === 'http:'
  } catch {
    return false
  }
}
