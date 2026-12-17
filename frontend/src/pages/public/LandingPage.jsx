import {
  ArrowRight,
  BarChart3,
  BrainCircuit,
  CalendarCheck,
  Camera,
  CheckCircle2,
  Compass,
  Database,
  Map,
  MapPin,
  ScanSearch,
  ShieldCheck,
  Smartphone,
  Sparkles,
  TrendingUp,
} from 'lucide-react'
import Button from '../../components/ui/Button'
import AvailabilityBar from '../../components/parking/AvailabilityBar'
import { useAuth } from '../../context/AuthContext'
import { useAsync } from '../../hooks/useAsync'
import { locationsApi } from '../../api/endpoints'
import { formatMoney } from '../../utils/format'

const STEPS = [
  { icon: Compass, title: 'Search', text: 'Find car parks around you on the map, with live free spaces, prices and opening hours.' },
  { icon: CalendarCheck, title: 'Book', text: 'Pick your time slot and your exact space. The price is shown before you confirm.' },
  { icon: MapPin, title: 'Park', text: 'Follow your booking in real time and get directions. Cancel for free before arrival.' },
]

const FEATURES = [
  { icon: Map, title: 'Interactive map', text: 'All locations on one map, colour-coded by availability and sorted by distance.' },
  { icon: CalendarCheck, title: 'Guaranteed booking', text: 'A space can never be booked twice for the same period — enforced by the database itself.' },
  { icon: Smartphone, title: 'Responsive', text: 'Designed for phone, tablet and desktop: book on the move, manage from the office.' },
  { icon: BarChart3, title: 'Operator dashboard', text: 'Occupancy, revenue, reservations and users in one administration console.' },
  { icon: ShieldCheck, title: 'Secure by design', text: 'JWT authentication, hashed passwords, role-based access and validated inputs.' },
  { icon: BrainCircuit, title: 'AI-assisted', text: 'Camera-based occupancy detection and availability forecasting support operators.' },
]

const AI_MODULES = [
  {
    icon: ScanSearch,
    title: 'Vehicle & occupancy detection',
    text: 'Each parking space is cropped from the camera image and classified free / occupied by a convolutional network built for the public CNRPark+EXT and PKLot datasets (sunny, cloudy and rainy scenes). A COCO-pretrained YOLO detector offers a second, independent opinion.',
    tags: ['CNN classifier', 'YOLO', 'OpenCV'],
  },
  {
    icon: TrendingUp,
    title: 'Occupancy forecasting',
    text: 'A machine-learning regressor learns occupancy patterns from historical records — location, day of the week and time of day — and forecasts how full each car park will be.',
    tags: ['Gradient boosting', 'Time-based validation'],
  },
  {
    icon: Sparkles,
    title: 'Smart recommendation',
    text: 'Car parks are ranked by a transparent score combining distance, free spaces, price and predicted availability, so the suggestion can always be explained.',
    tags: ['Explainable scoring'],
  },
]

function LiveCard() {
  const { data: locations, loading, error } = useAsync(() => locationsApi.list(), [])
  if (loading) return <div className="h-80 animate-pulse rounded-3xl bg-white/10" />
  if (error || !locations?.length) {
    return (
      <div className="rounded-3xl border border-white/15 bg-white/5 p-6 text-sm text-navy-200">
        Live availability will appear here once the API is reachable.
      </div>
    )
  }
  const totals = locations.reduce(
    (acc, l) => ({ free: acc.free + l.availability.free_spaces, total: acc.total + l.availability.total_spaces }),
    { free: 0, total: 0 },
  )
  return (
    <div className="rounded-3xl border border-white/15 bg-white p-5 text-navy-950 shadow-2xl shadow-navy-950/40">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold text-navy-500">Live availability</p>
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-free">
          <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-free opacity-60" /><span className="relative inline-flex size-2 rounded-full bg-free" /></span>
          Live
        </span>
      </div>
      <p className="mt-2 text-4xl font-bold">
        {totals.free}
        <span className="text-lg font-medium text-navy-400"> / {totals.total} spaces free</span>
      </p>
      <ul className="mt-5 space-y-3">
        {locations.slice(0, 4).map((l) => (
          <li key={l.id}>
            <div className="mb-1.5 flex justify-between text-sm">
              <span className="font-medium">{l.name}</span>
              <span className="text-navy-500">
                <b className="text-navy-900">{l.availability.free_spaces}</b> free · {formatMoney(l.hourly_rate)}/h
              </span>
            </div>
            <AvailabilityBar availability={l.availability} />
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-navy-400">Data from the running API · sample locations</p>
    </div>
  )
}

export default function LandingPage() {
  const { isAuthenticated } = useAuth()
  return (
    <>
      {/* ---- Hero ---- */}
      <section className="relative overflow-hidden bg-navy-950 text-white">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(56,189,248,0.18),transparent_55%),radial-gradient(ellipse_at_bottom_left,rgba(29,78,216,0.35),transparent_50%)]" />
        <div className="pointer-events-none absolute inset-0 opacity-[0.07] [background-image:linear-gradient(white_1px,transparent_1px),linear-gradient(90deg,white_1px,transparent_1px)] [background-size:48px_48px]" />
        <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-4 py-20 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:py-28">
          <div className="animate-fade-in">
            <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-medium text-navy-100">
              <BrainCircuit className="size-3.5 text-accent" /> Computer vision · Forecasting · Online booking
            </span>
            <h1 className="mt-6 text-4xl font-bold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
              Find a parking space <span className="text-accent">before</span> you arrive.
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-navy-200">
              Smart Parking AI shows live availability, lets you book your exact space in seconds, and gives operators
              AI-powered insight into how their car parks are used.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button size="lg" variant="light" to="/parkings" icon={Map}>Find parking</Button>
              {!isAuthenticated && (
                <Button size="lg" to="/register">
                  Create a free account <ArrowRight className="size-4" />
                </Button>
              )}
            </div>
            <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-navy-300">
              {['No double bookings', 'Free cancellation before arrival', 'Price shown upfront'].map((t) => (
                <li key={t} className="inline-flex items-center gap-1.5"><CheckCircle2 className="size-4 text-accent" /> {t}</li>
              ))}
            </ul>
          </div>
          <LiveCard />
        </div>
      </section>

      {/* ---- How it works ---- */}
      <section className="bg-white py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <SectionTitle eyebrow="How it works" title="Parked in three steps" />
          <ol className="mt-12 grid gap-6 md:grid-cols-3">
            {STEPS.map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="relative rounded-2xl border border-navy-100 bg-navy-50/50 p-6">
                <span className="absolute right-5 top-4 text-5xl font-bold text-navy-100">{i + 1}</span>
                <span className="grid size-12 place-items-center rounded-xl bg-navy-900 text-white"><Icon className="size-6" /></span>
                <h3 className="mt-5 text-lg font-semibold text-navy-950">{title}</h3>
                <p className="mt-2 text-navy-600">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* ---- Features ---- */}
      <section className="py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <SectionTitle eyebrow="Features" title="Everything drivers and operators need" />
          <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <div key={title} className="rounded-2xl border border-navy-100 bg-white p-6 shadow-card transition hover:-translate-y-0.5">
                <Icon className="size-6 text-brand" />
                <h3 className="mt-4 font-semibold text-navy-950">{title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-navy-600">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---- AI technology ---- */}
      <section id="ai" className="bg-navy-950 py-20 text-white">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <SectionTitle eyebrow="AI technology" title="Computer vision and machine learning, used honestly" light />
          <p className="mt-4 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300/30 bg-amber-300/10 px-3 py-1 text-xs font-semibold text-amber-200">
              In development — model training and evaluation in progress
            </span>
          </p>
          <p className="mx-auto mt-4 max-w-2xl text-center text-navy-300">
            The models are developed on public, peer-reviewed datasets and published with their evaluation metrics
            (accuracy, precision, recall, F1). Every AI result shown in the platform is labelled either <b className="text-white">REAL</b> (produced by a trained model on a real image) or{' '}
            <b className="text-white">DEMO</b> (sample data, when no model or camera is connected).
          </p>
          <div className="mt-12 grid gap-6 lg:grid-cols-3">
            {AI_MODULES.map(({ icon: Icon, title, text, tags }) => (
              <div key={title} className="rounded-2xl border border-white/10 bg-white/5 p-6">
                <span className="grid size-11 place-items-center rounded-xl bg-accent/15 text-accent"><Icon className="size-6" /></span>
                <h3 className="mt-5 text-lg font-semibold">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-navy-300">{text}</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  {tags.map((t) => (
                    <span key={t} className="rounded-full bg-white/10 px-2.5 py-0.5 text-xs text-navy-100">{t}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="mt-10 grid gap-4 sm:grid-cols-3">
            {[
              { icon: Camera, label: 'Input', value: 'Camera images of the car park' },
              { icon: Database, label: 'Training data', value: 'CNRPark+EXT · PKLot' },
              { icon: ShieldCheck, label: 'Evaluation', value: 'Leak-free splits by camera and by day' },
            ].map(({ icon: Icon, label, value }) => (
              <div key={label} className="flex items-center gap-3 rounded-xl border border-white/10 px-4 py-3">
                <Icon className="size-5 text-accent" />
                <div>
                  <p className="text-xs uppercase tracking-wider text-navy-400">{label}</p>
                  <p className="text-sm font-medium">{value}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---- Call to action ---- */}
      <section className="py-20">
        <div className="mx-auto max-w-5xl px-4 sm:px-6">
          <div className="relative overflow-hidden rounded-3xl bg-brand px-8 py-14 text-center text-white shadow-xl">
            <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top,rgba(255,255,255,0.18),transparent_60%)]" />
            <h2 className="relative text-3xl font-bold tracking-tight sm:text-4xl">Stop circling the block.</h2>
            <p className="relative mx-auto mt-3 max-w-xl text-blue-100">
              Create your account in less than a minute and book your next space now.
            </p>
            <div className="relative mt-8 flex flex-wrap justify-center gap-3">
              <Button size="lg" variant="light" to={isAuthenticated ? '/parkings' : '/register'}>
                {isAuthenticated ? 'Book a space' : 'Get started — it’s free'}
              </Button>
              <Button size="lg" variant="ghost" to="/parkings" className="text-white hover:bg-white/10">Browse car parks</Button>
            </div>
          </div>
        </div>
      </section>
    </>
  )
}

function SectionTitle({ eyebrow, title, light }) {
  return (
    <div className="text-center">
      <p className={`text-sm font-semibold uppercase tracking-wider ${light ? 'text-accent' : 'text-brand'}`}>{eyebrow}</p>
      <h2 className={`mt-2 text-3xl font-bold tracking-tight sm:text-4xl ${light ? 'text-white' : 'text-navy-950'}`}>{title}</h2>
    </div>
  )
}
