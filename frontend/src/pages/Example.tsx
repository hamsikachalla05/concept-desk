import { ArrowRight, FileDown, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ReportView } from '../components/ReportView'
import demo from '../data/demo-report.json'
import { api, ApiError } from '../lib/api'
import type { Report } from '../lib/types'

export default function Example() {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  return (
    <ReportView
      report={demo as unknown as Report}
      back={{ to: '/', label: 'Overview' }}
      actions={
        <>
          <button className="btn-secondary btn-sm" disabled={busy} onClick={async () => {
            setBusy(true); setErr(null)
            try { await api.downloadPdf('demo', 'concept-desk-demo-report.pdf') } catch (e) { setErr(e instanceof ApiError ? e.message : 'PDF failed') } finally { setBusy(false) }
          }}>
            {busy ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FileDown className="h-[18px] w-[18px] text-primary" aria-hidden="true" />} Export demo PDF
          </button>
          <Link to="/new" className="btn-primary btn-sm">Research your own idea <ArrowRight className="h-4 w-4" aria-hidden="true" /></Link>
          {err && <p role="alert" className="w-full text-sm text-secondary">{err}</p>}
        </>
      }
    />
  )
}
