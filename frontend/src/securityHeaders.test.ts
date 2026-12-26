import { describe, expect, it } from 'vitest'
import nginxHeaders from '../nginx-security-headers.conf?raw'
import { apiOrigin, contentSecurityPolicy, SECURITY_HEADERS } from './securityHeaders'

describe('security headers', () => {
  it('nginx serves the same headers the e2e tests run under', () => {
    const fromNginx = Object.fromEntries(
      [...nginxHeaders.matchAll(/^add_header\s+(\S+)\s+"([^"]*)"\s+always;/gm)].map((m) => [m[1], m[2]]),
    )
    expect(fromNginx).toEqual(SECURITY_HEADERS)
  })

  it('allows a cross-origin API base URL in connect-src, and only that origin', () => {
    expect(contentSecurityPolicy('https://api.example.org/v1')).toContain("connect-src 'self' https://api.example.org;")
    expect(contentSecurityPolicy()).toContain("connect-src 'self';")
    for (const sameOrigin of [undefined, '', '/api-base', 'javascript:alert(1)']) expect(apiOrigin(sameOrigin)).toBeNull()
  })
})
