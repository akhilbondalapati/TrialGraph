import { describe, expect, it } from 'vitest'
import nginxHeaders from '../nginx-security-headers.conf?raw'
import { SECURITY_HEADERS } from './securityHeaders'

describe('security headers', () => {
  it('nginx serves the same headers the e2e tests run under', () => {
    const fromNginx = Object.fromEntries(
      [...nginxHeaders.matchAll(/^add_header\s+(\S+)\s+"([^"]*)"\s+always;/gm)].map((m) => [m[1], m[2]]),
    )
    expect(fromNginx).toEqual(SECURITY_HEADERS)
  })
})
