import { Link } from 'react-router-dom'

export default function Logo({ light = false, to = '/' }) {
  return (
    <Link to={to} className="flex items-center gap-2.5" aria-label="Smart Parking AI, home">
      <span className={`grid size-9 place-items-center rounded-xl ${light ? 'bg-white text-navy-900' : 'bg-navy-900 text-white'}`}>
        <svg viewBox="0 0 32 32" className="size-6" aria-hidden>
          <path d="M11 24V8h6.5a5 5 0 0 1 0 10H11" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx="23.5" cy="23.5" r="2.5" fill="#38bdf8" />
        </svg>
      </span>
      <span className={`text-lg font-bold tracking-tight ${light ? 'text-white' : 'text-navy-950'}`}>
        Smart Parking <span className="text-accent">AI</span>
      </span>
    </Link>
  )
}
