import { Menu, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'

export function Mark({ className = '' }: { className?: string }) {
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" fill="none" aria-hidden="true" className={className}>
      <rect x="3" y="4" width="20" height="18" rx="4" stroke="currentColor" strokeWidth="1.75" />
      <path d="M8 10C10 7 16 7 18 10" className="text-secondary" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
      <circle cx="13" cy="15" r="2.5" fill="currentColor" />
    </svg>
  )
}

export function Logo({ className = '' }: { className?: string }) {
  return (
    <Link to="/" className={`inline-flex shrink-0 items-center gap-2 text-primary transition-opacity duration-150 hover:opacity-85 ${className}`} aria-label="concept desk. home">
      <Mark />
      <span className="whitespace-nowrap font-display text-title-lg text-ink">
        concept desk<span className="text-secondary">.</span>
      </span>
    </Link>
  )
}

const links = [
  { to: '/', label: 'Overview', end: true },
  { to: '/example', label: 'Example report', end: false },
  { to: '/desk', label: 'My Desk', end: false },
]

export function Nav() {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname, loc.hash])

  return (
    <header className="no-print sticky top-0 z-40 border-b border-line bg-surface">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-50 focus:rounded-sm focus:bg-surface focus:px-3 focus:py-2">
        Skip to content
      </a>
      <nav className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6" aria-label="Primary">
        <Logo />
        <ul className="hidden items-center gap-6 md:flex">
          {links.map((l) => (
            <li key={l.to}>
              <NavLink
                to={l.to}
                end={l.end}
                className={({ isActive }) =>
                  `inline-block whitespace-nowrap border-b-2 py-5 text-sm font-medium transition-colors duration-150 ${isActive ? 'border-primary text-primary' : 'border-transparent text-ink-muted hover:text-primary'}`
                }
              >
                {l.label}
              </NavLink>
            </li>
          ))}
          <li>
            <Link to="/new" className="btn-primary btn-sm">Explore an idea</Link>
          </li>
        </ul>
        <button className="btn-ghost md:hidden" aria-expanded={open} aria-controls="mobile-menu" onClick={() => setOpen((o) => !o)}>
          {open ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
          <span className="sr-only">Menu</span>
        </button>
      </nav>
      {open && (
        <div id="mobile-menu" className="border-t border-line bg-surface px-4 pb-5 md:hidden">
          <ul className="flex flex-col gap-1 pt-3">
            {links.map((l) => (
              <li key={l.to}>
                <NavLink to={l.to} end={l.end} className={({ isActive }) => `block py-2.5 text-sm font-medium ${isActive ? 'text-primary' : 'text-ink-muted hover:text-primary'}`}>
                  {l.label}
                </NavLink>
              </li>
            ))}
            <li className="pt-2">
              <Link to="/new" className="btn-primary w-full">Explore an idea</Link>
            </li>
          </ul>
        </div>
      )}
    </header>
  )
}

export function Footer() {
  return (
    <footer className="no-print mt-12 border-t border-line bg-surface-low">
      <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-4 px-4 py-6 sm:flex-row sm:items-center sm:px-6">
        <div className="max-w-xl">
          <p className="text-body-sm text-ink-muted">
            <span className="font-display text-ink">concept desk<span className="text-secondary">.</span></span> Evidence-first idea research.
            No account or subscription required.
          </p>
          <p className="mt-1 text-label-md text-ink-muted">
            Reports are a starting point for your own judgement, not a guarantee. Every claim cites a retrieved source, and every report
            lists what was not searched.
          </p>
        </div>
        <nav aria-label="Footer">
          <ul className="flex flex-wrap items-center gap-6 text-label-md font-medium">
            <li><Link className="text-ink hover:text-secondary" to="/">Overview</Link></li>
            <li><Link className="text-ink hover:text-secondary" to="/new">New idea</Link></li>
            <li><Link className="text-ink hover:text-secondary" to="/example">Example report</Link></li>
            <li><Link className="text-ink hover:text-secondary" to="/desk">My Desk</Link></li>
            <li><Link className="text-ink hover:text-secondary" to="/#evidence">How evidence is labelled</Link></li>
          </ul>
        </nav>
      </div>
    </footer>
  )
}

export function Layout() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (hash) {
      const el = document.getElementById(hash.slice(1))
      if (el) {
        el.scrollIntoView()
        return
      }
    }
    window.scrollTo(0, 0)
  }, [pathname, hash])
  return (
    <div className="flex min-h-screen flex-col">
      <Nav />
      <main id="main" className="flex-1">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
