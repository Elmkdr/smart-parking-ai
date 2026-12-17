import { Compass } from 'lucide-react'
import Button from '../../components/ui/Button'

export default function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center px-4 text-center">
      <span className="grid size-14 place-items-center rounded-full bg-navy-100 text-navy-600"><Compass className="size-7" /></span>
      <p className="mt-6 text-sm font-semibold uppercase tracking-wider text-brand">Error 404</p>
      <h1 className="mt-2 text-3xl font-bold tracking-tight text-navy-950">This page does not exist</h1>
      <p className="mt-2 text-navy-500">The link may be broken or the page may have moved.</p>
      <div className="mt-8 flex gap-3">
        <Button to="/">Home</Button>
        <Button variant="secondary" to="/parkings">Find parking</Button>
      </div>
    </div>
  )
}
