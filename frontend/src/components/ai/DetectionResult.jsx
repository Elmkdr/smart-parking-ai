import { CarFront, CircleParking, Gauge, Percent, ScanSearch } from 'lucide-react'
import Card, { CardHeader } from '../ui/Card'
import Badge from '../ui/Badge'
import StatTile from '../charts/StatTile'
import { useBlobUrl } from '../../hooks/useBlobUrl'
import { aiApi } from '../../api/endpoints'
import { formatDateTime } from '../../utils/datetime'
import { METHODS } from './DetectionForm'

const SOURCE = { sample: 'Sample image', image: 'Uploaded image', video: 'Uploaded video' }

/** One stored detection run: annotated image, counts, per-space states. */
export default function DetectionResult({ run }) {
  const img = useBlobUrl(() => aiApi.detectionImage(run.id), [run.id])
  const r = run.results ?? {}
  const agreement = run.agreement
  return (
    <Card className="mb-6" aria-live="polite">
      <CardHeader
        icon={ScanSearch}
        title={`Detection #${run.id} — ${run.location_name ?? 'deleted location'}`}
        subtitle={`${formatDateTime(run.created_at)} · ${SOURCE[run.source_kind] ?? run.source_kind}${r.source?.taken_at ? ` (PKLot, ${r.source.taken_at}, ${r.source.weather})` : ''}`}
        action={
          <div className="flex flex-wrap justify-end gap-1.5">
            <Badge tone="green">Real result</Badge>
            <Badge tone={run.method === 'classifier' ? 'navy' : 'blue'}>{METHODS[run.method]?.label ?? run.method}</Badge>
            {run.applied_to_spaces && <Badge tone="amber">Applied to live status</Badge>}
          </div>
        }
      />
      <div className="grid gap-5 p-5 xl:grid-cols-[3fr_2fr]">
        <figure>
          <div className="aspect-video overflow-hidden rounded-xl bg-navy-50">
            {img.url && <img src={img.url} alt={`Annotated image: ${run.occupied_count} of ${run.total_spaces} spaces occupied`} className="size-full object-contain" />}
            {img.error && <p className="p-4 text-sm text-red-700">{img.error.message}</p>}
          </div>
          <figcaption className="mt-2 text-xs text-navy-500">
            Red outline with a cross = occupied, green outline = free.{run.method === 'yolo' && ' Amber boxes = vehicles found by YOLO.'}
          </figcaption>
        </figure>
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <StatTile icon={CircleParking} label="Spaces analysed" value={run.total_spaces} />
            <StatTile icon={CarFront} label="Occupied" value={run.occupied_count} accent="occupied" />
            <StatTile icon={CircleParking} label="Free" value={run.free_count} accent="free" />
            <StatTile icon={Percent} label="Occupancy" value={`${(100 * run.occupancy_rate).toFixed(1)} %`} />
          </div>
          <dl className="grid grid-cols-2 gap-2 text-sm">
            <dt className="text-navy-500">Model</dt>
            <dd className="text-navy-900">{run.model_name} <span className="text-navy-500">{run.model_version}</span></dd>
            <dt className="text-navy-500">Trained by us</dt>
            <dd className="text-navy-900">{r.model?.trained_by_us ? 'Yes (Phase 5)' : 'No — pretrained on COCO'}</dd>
            <dt className="inline-flex items-center gap-1 text-navy-500"><Gauge className="size-3.5" aria-hidden />Inference</dt>
            <dd className="tabular-nums text-navy-900">{run.inference_ms != null ? `${Math.round(run.inference_ms)} ms` : '—'}{r.source?.frames_analysed ? ` (last frame of ${r.source.frames_analysed})` : ''}</dd>
            {r.vehicles_detected != null && (<><dt className="text-navy-500">Vehicles detected</dt><dd className="text-navy-900">{r.vehicles_detected}</dd></>)}
            {run.applied_to_spaces && (<><dt className="text-navy-500">Status changes</dt><dd className="text-navy-900">{r.status_changes}</dd></>)}
          </dl>
          {agreement && (
            <p className="rounded-lg bg-navy-50 p-3 text-sm text-navy-800">
              Agreement with the {agreement.reference}: <strong className="tabular-nums">{agreement.agree}/{agreement.labelled}</strong> spaces
              ({((100 * agreement.agree) / Math.max(agreement.labelled, 1)).toFixed(1)} %).
              {agreement.labelled < run.total_spaces && ` ${run.total_spaces - agreement.labelled} spaces have no official label and are not scored.`}
            </p>
          )}
        </div>
      </div>
      {r.timeline && (
        <div className="border-t border-navy-100 px-5 py-4">
          <h3 className="mb-2 text-sm font-semibold text-navy-900">Video frames analysed</h3>
          <table className="w-full max-w-md text-sm">
            <thead><tr className="text-left text-navy-500"><th className="py-1 font-medium">Time</th><th className="font-medium">Occupied</th><th className="font-medium">Free</th><th className="font-medium">Occupancy</th></tr></thead>
            <tbody className="tabular-nums">
              {r.timeline.map((f) => (
                <tr key={f.t_seconds} className="border-t border-navy-50"><td className="py-1">{f.t_seconds.toFixed(1)} s</td><td>{f.occupied}</td><td>{f.free}</td><td>{(100 * f.occupancy_rate).toFixed(1)} %</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {r.spaces && (
        <div className="border-t border-navy-100 px-5 py-4">
          <h3 className="mb-2 text-sm font-semibold text-navy-900">Per space</h3>
          <ul className="flex flex-wrap gap-1.5" aria-label="State of each space">
            {r.spaces.map((s) => (
              <li key={s.space_id ?? s.code}
                  title={`${s.code}: ${s.occupied ? 'occupied' : 'free'} (score ${s.score})`}
                  className={`rounded-md px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${s.occupied ? 'bg-red-50 text-red-800 ring-red-200' : 'bg-emerald-50 text-emerald-800 ring-emerald-200'}`}>
                {s.code} <span className="font-normal">{s.occupied ? '· occupied' : '· free'}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  )
}
