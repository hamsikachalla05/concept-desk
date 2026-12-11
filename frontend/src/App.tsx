import { lazy, Suspense } from 'react'
import { createBrowserRouter, Link, RouterProvider } from 'react-router-dom'
import { PressedFlower } from './components/Botanicals'
import { Layout } from './components/Layout'
import Landing from './pages/Landing'

const NewIdea = lazy(() => import('./pages/NewIdea'))
const Analysis = lazy(() => import('./pages/Analysis'))
const Desk = lazy(() => import('./pages/Desk'))
const Example = lazy(() => import('./pages/Example'))

function NotFound() {
  return (
    <div className="mx-auto max-w-lg px-5 py-24 text-center">
      <PressedFlower className="mx-auto h-28 w-28" />
      <h1 className="mt-5 text-5xl">This page wandered off.</h1>
      <p className="mt-3 text-bark">We couldn't find what you were looking for.</p>
      <Link to="/" className="btn-primary mt-7">Back to the desk</Link>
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
