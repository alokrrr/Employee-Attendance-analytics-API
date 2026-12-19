import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ShieldAlert } from 'lucide-react'
import { anomalies } from '../api/domains'
import { todayIso } from '../utils'
import { LoadingBlock } from '../components/Loading'
import { EmptyState } from '../components/EmptyState'

export default function AnomalyPage() {
  const [department, setDepartment] = useState('')
  const [filters, setFilters] = useState({
    start_date: todayIso().slice(0, 8) + '01',
    end_date: todayIso(),
  })
  const query = useQuery({
    queryKey: ['anomalies', department, filters],
    queryFn: () =>
      anomalies({
        department: department || undefined,
        start_date: filters.start_date,
        end_date: filters.end_date,
        limit: 50,
      }),
  })

  if (query.isLoading) return <LoadingBlock label="Loading anomaly findings..." />

  return (
    <div className="space-y-6">
      <section className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-3">
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">Department</span>
          <input value={department} onChange={(event) => setDepartment(event.target.value)} placeholder="Engineering" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" />
        </label>
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">From</span>
          <input type="date" value={filters.start_date} onChange={(event) => setFilters((value) => ({ ...value, start_date: event.target.value }))} className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" />
        </label>
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">To</span>
          <input type="date" value={filters.end_date} onChange={(event) => setFilters((value) => ({ ...value, end_date: event.target.value }))} className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" />
        </label>
      </section>

      <section className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        <p className="font-semibold">Human review required</p>
        <p className="mt-1">Anomaly findings are decision-support signals, not proof of misconduct or a disciplinary decision.</p>
      </section>

      {query.data?.items?.length ? (
        <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {query.data.items.map((item: {
            attendance_reference: string
            category: string
            detection_method: string[]
            anomaly_score: number | null
            explanation: string
            recommended_action: string
          }, index: number) => (
            <article key={`${item.attendance_reference}-${index}`} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-start justify-between gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-50 text-amber-700">
                  <ShieldAlert className="h-5 w-5" />
                </div>
                <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700">Review required</span>
              </div>
              <h3 className="mt-4 font-bold text-slate-950">{item.category}</h3>
              <p className="mt-2 text-sm text-slate-600">{item.explanation}</p>
              <p className="mt-3 text-xs text-slate-500">{item.detection_method.join(' + ')}</p>
              {item.anomaly_score !== null && (
                <p className="mt-2 text-sm font-semibold text-slate-800">Score: {item.anomaly_score}</p>
              )}
              <p className="mt-3 text-xs text-slate-500">Reference: {item.attendance_reference}</p>
              <p className="mt-3 text-sm text-slate-700">{item.recommended_action}</p>
            </article>
          ))}
        </section>
      ) : (
        <EmptyState title="No flagged records" description="No matching anomaly findings are available for this date range." />
      )}
    </div>
  )
}
