import { Link } from 'react-router-dom'
import Logo from './Logo'

export default function Footer() {
  return (
    <footer className="bg-navy-950 text-navy-200">
      <div className="mx-auto grid max-w-7xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-4">
        <div className="md:col-span-2">
          <Logo light />
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-navy-300">
            An intelligent parking management platform: real-time availability, online booking, computer-vision
            occupancy detection and occupancy forecasting.
          </p>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-white">Platform</h3>
          <ul className="mt-3 space-y-2 text-sm">
            <li><Link to="/parkings" className="hover:text-white">Find parking</Link></li>
            <li><Link to="/register" className="hover:text-white">Create an account</Link></li>
            <li><a href="/#ai" className="hover:text-white">AI technology</a></li>
          </ul>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-white">Data sources</h3>
          <ul className="mt-3 space-y-2 text-sm text-navy-300">
            <li>PKLot (UFPR) — CC BY 4.0</li>
            <li>CNRPark+EXT (CNR-ISTI) — ODbL 1.0</li>
            <li>Map © OpenStreetMap contributors</li>
          </ul>
        </div>
      </div>
      <div className="border-t border-navy-800">
        <p className="mx-auto max-w-7xl px-4 py-5 text-xs text-navy-400 sm:px-6">
          © {new Date().getFullYear()} Smart Parking AI — Master's project. Parking locations shown are sample data.
        </p>
      </div>
    </footer>
  )
}
