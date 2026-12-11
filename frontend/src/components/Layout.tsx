import { Menu, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Sparkle, Sprig } from './Botanicals'

export function Logo({ className = '' }: { className?: string }) {
  return (
    <Link to="/" className={`group inline-flex items-end gap-1.5 ${className}`} aria-label="concept desk. home">
      <Sprig className="h-9 w-7 -translate-y-0.5 transition-transform duration-500 group-hover:-rotate-6" />
      <span className="font-display text-[1.7rem] font-semibold leading-none tracking-tight text-oxblood">
        concept desk<span className="text-clay">.</span>
      </span>
    </Link>
  )
}

const links = [
  { to: '/#how', label: 'How it works' },
  { to: '/example', label: 'Example report' },
  { to: '/desk', label: 'My desk' },
]

export function Nav() {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname, loc.hash])

  return (
    <header className="no-print sticky top-0 z-40 border-b border-sand/60 bg-ivory/90 backdrop-blur-[2px]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-50 focus:bg-cream focus:px-3 focus:py-2">
        Skip to content
      </a>
      <nav className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3.5 sm:px-8" aria-label="Main">
        <Logo />
        <ul className="hidden items-center gap-1 md:flex">
          {links.map((l) => (
            <li key={l.to}>
              <NavLink
                to={l.to}
                className={({ isActive }) =>
                  `rounded-[3px] px-3 py-2 text-sm transition-colors hover:text-oxblood ${isActive && !l.to.includes('#') ? 'text-oxblood' : 'text-olive'}`
                }
              >
                {l.label}
              </NavLink>
            </li>
          ))}
          <li className="ml-3">
            <Link to="/new" className="btn-primary btn-sm">
              Explore an idea
            </Link>
          </li>
        </ul>
        <button className="btn-ghost md:hidden" aria-expanded={open} aria-controls="mobile-menu" onClick={() => setOpen((o) => !o)}>
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          <span className="sr-only">Menu</span>
        </button>
      </nav>
      {open && (
        <div id="mobile-menu" className="border-t border-sand/60 bg-ivory px-5 pb-5 md:hidden">
          <ul className="flex flex-col gap-1 pt-3">
            {links.map((l) => (
              <li key={l.to}>
                <Link to={l.to} className="block py-2.5 text-olive hover:text-oxblood">
                  {l.label}
                </Link>
              </li>
            ))}
            <li className="pt-2">
              <Link to="/new" className="btn-primary w-full">
                Explore an idea
              </Link>
            </li>
          </ul>
        </div>
      )}
    </header>
  )
}

export function Footer() {
  return (
    <footer className="no-print mt-24 border-t border-sand/70 bg-paper/60">
      <div className="mx-auto grid max-w-6xl gap-10 px-5 py-14 sm:px-8 md:grid-cols-[1.4fr_1fr_1fr]">
        <div>
          <Logo />
          <p className="mt-3 max-w-xs font-display text-lg italic text-olive">A little desk for big ideas.</p>
          <p className="hand mt-4 text-xl">
            ideas deserve investigation <Sparkle className="inline h-3 w-3 text-powder" />
          </p>
        </div>
        <div>
          <p className="eyebrow mb-3">The desk</p>
          <ul className="space-y-2 text-sm">
            <li><Link className="text-moss hover:text-oxblood" to="/new">Explore an idea</Link></li>
            <li><Link className="text-moss hover:text-oxblood" to="/desk">My desk</Link></li>
            <li><Link className="text-moss hover:text-oxblood" to="/example">Example report</Link></li>
          </ul>
        </div>
        <div>
          <p className="eyebrow mb-3">Our promise</p>
          <ul className="space-y-2 text-sm text-moss">
            <li><Link className="hover:text-oxblood" to="/#evidence">How we handle evidence</Link></li>
            <li>No invented sources, ever.</li>
            <li>Limitations shown on every report.</li>
          </ul>
        </div>
      </div>
      <div className="border-t border-sand/50">
        <p className="mx-auto max-w-6xl px-5 py-5 text-xs text-olive sm:px-8">
          © {new Date().getFullYear()} concept desk. Research reports are a starting point for your own judgement, not a guarantee.
        </p>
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
        el.scrollIntoView({ behavior: 'smooth' })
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
