import { TrendingUp } from 'lucide-react'
import Card, { CardHeader } from '../ui/Card'
import Spinner from '../ui/Spinner'
import ChartCard from '../charts/ChartCard'
import ForecastChart, { ForecastTable, markSlotFor } from '../charts/ForecastChart'
import { predictionsApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { seriesName } from '../../utils/forecast'

const dayLabel = (d) => new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
  .format(new Date(`${d}T12:00:00Z`))

/**
 * Predicted occupancy of a car park on the chosen day, with the chosen arrival
 * time marked. Car parks without recorded history say so instead of showing a
 * made-up curve.
 */
export default function ForecastCard({ locationId, date, arrival }) {
  const f = useAsync(() => predictionsApi.locationForecast(locationId, date), [locationId, date], { enabled: !!date })
  if (f.loading && !f.data) {
    return <Card><CardHeader icon={TrendingUp} title="Predicted occupancy" /><div className="grid h-40 place-items-center"><Spinner /></div></Card>
  }
  if (f.error || !f.data) return null // the booking flow does not depend on it
  if (!f.data.available) {
    return (
      <Card>
        <CardHeader icon={TrendingUp} title="Predicted occupancy" subtitle="Not available for this car park" />
        <p className="px-5 py-4 text-sm text-navy-600">{f.data.reason}</p>
      </Card>
    )
  }
  const d = f.data
  const first = d.points[0].time
  const last = d.points[d.points.length - 1].time
  const outside = arrival && !markSlotFor(d.points, arrival)
  return (
    <ChartCard
      title={`Predicted occupancy — ${dayLabel(d.date)}`}
      subtitle={`Typical ${d.day_type}, learned from the real recordings of ${seriesName(d.series)}`}
      table={<ForecastTable points={d.points} />}
      footer={`${outside ? `Your arrival (${arrival}) is outside the predicted hours. ` : ''}AI prediction (model ${d.model_version}), not a live measurement: a typical-day profile of the recorded car park. Hours outside ${first}–${last} were not recorded often enough to predict.`}
    >
      <ForecastChart points={d.points} markTime={arrival} markLabel="arrival" height={220} />
    </ChartCard>
  )
}
