/**
 * Response headers for the web app. Served by nginx in deployment (nginx-security-headers.conf,
 * kept equal to SECURITY_HEADERS by securityHeaders.test.ts) and by `vite preview`, so the e2e
 * tests run the built app under the same Content-Security-Policy.
 *
 * The app loads nothing from other origins: scripts, styles and fonts are bundled, and external
 * links only navigate. The API is same-origin (/api is proxied) unless the build sets
 * VITE_API_BASE_URL to another origin; that origin must then be allowed in connect-src.
 */

/** Origin of an absolute API base URL, or null when the API is same-origin (empty or relative). */
export function apiOrigin(apiBaseUrl: string | undefined): string | null {
  if (!apiBaseUrl) return null
  try {
    const { origin, protocol } = new URL(apiBaseUrl)
    return protocol === 'https:' || protocol === 'http:' ? origin : null
  } catch {
    return null // relative path: same origin
  }
}

export function contentSecurityPolicy(apiBaseUrl?: string): string {
  const api = apiOrigin(apiBaseUrl)
  return [
    "default-src 'self'",
    "script-src 'self'",
    // Cytoscape inserts one fixed <style> (".__________cytoscape_container { position: relative; }");
    // it is allowed by its hash, so no other inline style can run
    `style-src 'self' 'sha256-pgvDUBa4IjFA2yuSJ2cqcyxmNYJMborsd0ORcRv9vw8='`,
    "img-src 'self' data:",
    "font-src 'self'",
    api ? `connect-src 'self' ${api}` : "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; ')
}

export function securityHeaders(apiBaseUrl?: string): Record<string, string> {
  return {
    'Content-Security-Policy': contentSecurityPolicy(apiBaseUrl),
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=()',
  }
}

/** The headers for a same-origin API: what nginx-security-headers.conf serves. */
export const SECURITY_HEADERS = securityHeaders()
