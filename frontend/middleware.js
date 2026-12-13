// Vercel Routing Middleware. This file is outside Vite's browser bundle.
// All paths, including assets, deep links and API rewrites, require the invitation.
export default async function middleware(request) {
  const password = process.env.BETA_PASSWORD
  const headers = { 'Cache-Control': 'private, no-store' }
  if (!password || !/^[!-~]{24,}$/.test(password)) {
    return new Response(null, { status: 503, headers })
  }
  const digest = value => crypto.subtle.digest('SHA-256', new TextEncoder().encode(value))
  const [expected, supplied] = await Promise.all([
    digest('Basic ' + btoa('beta:' + password)),
    digest(request.headers.get('authorization') ?? ''),
  ])
  const bytes = new Uint8Array(supplied)
  const difference = new Uint8Array(expected).reduce((diff, byte, i) => diff | (byte ^ bytes[i]), 0)
  if (difference !== 0) {
    return new Response(null, {
      status: 401,
      headers: { ...headers, 'WWW-Authenticate': 'Basic realm="Concept Desk beta"' },
    })
  }
  // Same continuation as Vercel's next(). Preserve the header for the API's own check.
  return new Response(null, { headers: { 'x-middleware-next': '1' } })
}
