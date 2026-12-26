/**
 * Response headers for the web app. Served by nginx in deployment (nginx-security-headers.conf,
 * kept equal to this by securityHeaders.test.ts) and by `vite preview`, so the e2e tests run
 * the built app under the same Content-Security-Policy.
 *
 * The app loads nothing from other origins: scripts, styles and fonts are bundled, the API is
 * same-origin (/api is proxied), and external links only navigate.
 */
export const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  "script-src 'self'",
  // Cytoscape inserts one fixed <style> (".__________cytoscape_container { position: relative; }");
  // it is allowed by its hash, so no other inline style can run
  `style-src 'self' 'sha256-pgvDUBa4IjFA2yuSJ2cqcyxmNYJMborsd0ORcRv9vw8='`,
  "img-src 'self' data:",
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join('; ')

export const SECURITY_HEADERS: Record<string, string> = {
  'Content-Security-Policy': CONTENT_SECURITY_POLICY,
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=()',
}
