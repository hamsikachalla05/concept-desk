import { lazy, Suspense } from 'react'
import { createBrowserRouter, Link, RouterProvider } from 'react-router-dom'
import { Layout } from './components/Layout'
import Landing from './pages/Landing'

const NewIdea = lazy(() => import('./pages/NewIdea'))
const Analysis = lazy(() => import('./pages/Analysis'))
const Desk = lazy(() => import('./pages/Desk'))
const Example = lazy(() => import('./pages/Example'))

function NotFound() {
  return (
    <div className="mx-auto max-w-lg px-4 py-24 text-center sm:px-6">
      <p className="note-lg text-secondary">404</p>
      <h1 className="mt-2 text-headline-lg">We couldn't find that page.</h1>
      <p className="mt-3 text-body-md text-ink-muted">The address may be mistyped, or the page may have moved.</p>
      <Link to="/" className="btn-primary mt-7">Back to the overview</Link>
    </div>
  )
}

const wrap = (el: React.ReactNode) => <Suspense fallback={<div className="min-h-[60vh]" />}>{el}</Suspense>

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: '/', element: <Landing /> },
      { path: '/new', element: wrap(<NewIdea />) },
      { path: '/desk', element: wrap(<Desk />) },
      { path: '/analysis/:id', element: wrap(<Analysis />) },
      { path: '/example', element: wrap(<Example />) },
      { path: '*', element: <NotFound /> },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
