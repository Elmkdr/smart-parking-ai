import { Outlet } from 'react-router-dom'
import Footer from './Footer'
import Navbar from './Navbar'

/** Public pages: full-width content, footer. */
export function PublicLayout() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}

/** Application pages: constrained width. */
export function AppLayout() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="mx-auto w-full max-w-7xl flex-1 animate-fade-in px-4 py-8 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
