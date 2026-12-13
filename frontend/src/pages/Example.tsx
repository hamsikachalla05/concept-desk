import { ArrowRight, FileDown, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ReportView } from '../components/ReportView'
import brief from '../data/demo-brief.json'
import demo from '../data/demo-report.json'
import { api, ApiError } from '../lib/api'
import type { Brief, Report } from '../lib/types'

// The brief is made from the demo report by the server's own rules (backend/scripts/write_demo_brief.py).
const report = { ...(demo as unknown as Report), brief: brief as Brief }

export default function Example() {
  const [busy, setBusy] = useState<'brief' | 'deep' | null>(null)
  const [err, setErr] = useState<string | null>(null)
  return (
    <ReportView
      report={report}
      back={{ to: '/', label: 'Overview' }}
      actions={
        <>
          {(['brief', 'deep'] as const).map((v) => (
            <button key={v} className="btn-secondary btn-sm" disabled={busy !== null} aria-busy={busy === v} onClick={async () => {
              setBusy(v); setErr(null)
              try { await api.downloadPdf('demo', v === 'brief' ? 'concept-desk-demo-brief.pdf' : 'concept-desk-demo-report.pdf', v) } catch (e) { setErr(e instanceof ApiError ? e.message : 'PDF failed') } finally { setBusy(null) }
            }}>
              {busy === v ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FileDown className="h-[18px] w-[18px] text-primary" aria-hidden="true" />} {v === 'brief' ? 'Quick Brief PDF' : 'Deep Research PDF'}
            </button>
          ))}
          <Link to="/new" className="btn-primary btn-sm">Research your own idea <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
          {err && <p role="alert" className="w-full text-sm text-secondary">{err}</p>}
        </>
      }
    />
  )
}
