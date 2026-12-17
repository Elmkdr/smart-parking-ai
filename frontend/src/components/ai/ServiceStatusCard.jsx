import { Brain, CircleAlert, CircleCheck, Cpu, RefreshCw } from 'lucide-react'
import Card from '../ui/Card'
import Badge from '../ui/Badge'
import Button from '../ui/Button'

const pct = (v) => (v == null ? '—' : `${(100 * v).toFixed(2)} %`)

/** AI service availability and the *measured* quality of its two methods. */
export default function ServiceStatusCard({ status, loading, onRetry }) {
  if (loading && !status) {
    return <Card className="mb-6 h-28 animate-pulse p-5" aria-busy="true" />
  }
  if (!status?.available) {
    return (
      <Card className="mb-6 border-amber-200 bg-amber-50 p-5" role="status">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <CircleAlert className="mt-0.5 size-5 shrink-0 text-amber-700" aria-hidden />
            <div>
              <p className="font-semibold text-amber-950">AI service offline — no detection can run</p>
              <p className="mt-1 text-sm text-amber-900">{status?.error ?? 'Status unknown.'}</p>
              <p className="mt-2 text-sm text-amber-900">
                Start it with <code className="rounded bg-amber-100 px-1.5 py-0.5 text-xs">cd ai &amp;&amp; .venv/Scripts/python -m uvicorn service.app:app --port 8001</code>.
                No result is shown or simulated while it is offline.
              </p>
            </div>
          </div>
          <Button variant="secondary" size="sm" icon={RefreshCw} onClick={onRetry} loading={loading}>Check again</Button>
        </div>
      </Card>
    )
  }
  const { classifier, yolo, end_to_end_evaluation: e2e } = status.info
  const patches = classifier.card?.test_metrics_patches?.combined
  return (
    <div className="mb-6 grid gap-4 lg:grid-cols-2">
      <Card className="p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="grid size-9 place-items-center rounded-lg bg-navy-50 text-navy-700"><Brain className="size-5" aria-hidden /></span>
            <div>
              <h2 className="font-semibold text-navy-950">Trained classifier — MobileNetV3-Small</h2>
              <p className="text-sm text-navy-500">Trained by us on CNR-EXT + PKLot (Phase 5) · version {classifier.version}</p>
            </div>
          </div>
          <Badge tone="green" icon={CircleCheck}>Online</Badge>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
          <Metric label="Test F1 (patches)" value={pct(patches?.f1)} sub={patches ? `${patches.n.toLocaleString()} test patches` : null} />
          <Metric label="Test F1 (whole images)" value={pct(e2e?.classifier?.f1)} sub={e2e ? `${e2e.test_images} PKLot test images` : 'not evaluated'} />
          <Metric label="Exact count per image" value={pct(e2e?.classifier?.images_exact_count)} sub={e2e ? `MAE ${e2e.classifier.count_mae.toFixed(2)} spaces` : null} />
        </dl>
      </Card>
      <Card className="p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="grid size-9 place-items-center rounded-lg bg-navy-50 text-navy-700"><Cpu className="size-5" aria-hidden /></span>
            <div>
              <h2 className="font-semibold text-navy-950">Second method — YOLO (pretrained)</h2>
              <p className="text-sm text-navy-500">{yolo.weights} on COCO vehicles · <strong className="font-semibold">not trained by us</strong> · settings chosen on validation days</p>
            </div>
          </div>
          <Badge tone={yolo.available ? 'blue' : 'slate'}>{yolo.available ? 'Available' : 'Weights missing'}</Badge>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
          <Metric label="Test F1 (whole images)" value={pct(e2e?.yolo?.f1)} sub={e2e ? `${e2e.test_images} PKLot test images` : 'not evaluated'} />
          <Metric label="Exact count per image" value={pct(e2e?.yolo?.images_exact_count)} sub={e2e ? `MAE ${e2e.yolo.count_mae.toFixed(2)} spaces` : null} />
          <Metric label="Settings" value={`${yolo.imgsz}px`} sub={`conf ≥ ${yolo.conf} · cover ≥ ${yolo.min_coverage}`} />
        </dl>
      </Card>
    </div>
  )
}

function Metric({ label, value, sub }) {
  return (
    <div>
      <dt className="text-xs font-medium text-navy-500">{label}</dt>
      <dd className="text-lg font-bold tabular-nums text-navy-950">{value}</dd>
      {sub && <dd className="text-xs text-navy-500">{sub}</dd>}
    </div>
  )
}
