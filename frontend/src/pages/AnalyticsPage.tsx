import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { departmentSummary, leaderboard, monthlySummary, departmentTrend } from '../api/domains'
import { useAuth } from '../context/AuthContext'
import { currentMonth, monthEnd } from '../utils'
import { LoadingBlock } from '../components/Loading'
import { EmptyState } from '../components/EmptyState'

export default function AnalyticsPage() {
  const { user } = useAuth()
  const [month, setMonth] = useState(currentMonth())
  const [department, setDepartment] = useState('')
  const [trendDepartment, setTrendDepartment] = useState('')
  const summary = useQuery({
    queryKey: ['analytics-summary', month, department],
    queryFn: () => departmentSummary(month, department || undefined),
  })
  const board = useQuery({
    queryKey: ['analytics-leaderboard', month, department],
    queryFn: () => leaderboard(month, 10, department || undefined),
  })
  const monthly = useQuery({
    queryKey: ['analytics-monthly', user?.emp_code, month],
    enabled: Boolean(user?.emp_code),
    queryFn: () => monthlySummary(user!.emp_code!, month),
  })
  const trend = useQuery({
    queryKey: ['analytics-trend', trendDepartment, month],
    enabled: Boolean(trendDepartment),
    queryFn: () => departmentTrend(trendDepartment, `${month}-01`, monthEnd(month)),
  })

  if (summary.isLoading || board.isLoading) return <LoadingBlock label="Loading analytics..." />

  return (
    <div className="space-y-6">
      <section className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-3">
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">Month</span>
          <input type="month" value={month} onChange={(event) => setMonth(event.target.value)} className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" />
        </label>
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">Department summary filter</span>
          <input value={department} onChange={(event) => setDepartment(event.target.value)} placeholder="Engineering" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" />
        </label>
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">Trend department</span>
          <input value={trendDepartment} onChange={(event) => setTrendDepartment(event.target.value)} placeholder="Engineering" className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" />
        </label>
      </section>

      {monthly.data && (
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[
            ['Working days', monthly.data.working_days],
            ['Present days', monthly.data.present_days],
            ['Late records', monthly.data.late_count],
            ['Overtime minutes', monthly.data.total_overtime_minutes],
          ].map(([label, value]) => (
            <article key={String(label)} className="rounded-2xl border border-slate-200 bg-white p-5">
              <p className="text-sm text-slate-500">{label}</p>
              <p className="mt-2 text-2xl font-bold text-slate-950">{value}</p>
            </article>
          ))}
        </section>
      )}

      <section className="grid gap-6 xl:grid-cols-2">
        <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="font-bold text-slate-950">Department summary</h3>
          {summary.data?.items?.length ? (
            <div className="mt-5 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={summary.data.items}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="department" tickLine={false} axisLine={false} />
                  <YAxis tickLine={false} axisLine={false} />
                  <Tooltip />
                  <Bar dataKey="present_days" fill="#2563eb" radius={[6, 6, 0, 0]} name="Present days" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <EmptyState title="No department summary" description="No matching records exist for the selected month." />}
        </article>

        <article className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="font-bold text-slate-950">Late-arrival leaderboard</h3>
          {board.data?.items?.length ? (
            <div className="mt-4 divide-y divide-slate-100">
              {board.data.items.map((item: { rank: number; emp_code: string; name: string; total_late_minutes: number }) => (
                <div key={item.emp_code} className="flex items-center justify-between py-3">
                  <div className="flex items-center gap-3">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-100 text-xs font-bold">{item.rank}</span>
                    <div><p className="text-sm font-semibold">{item.name}</p><p className="text-xs text-slate-500">{item.emp_code}</p></div>
                  </div>
                  <p className="text-sm font-bold text-amber-700">{item.total_late_minutes} min</p>
                </div>
              ))}
            </div>
          ) : <EmptyState title="No leaderboard records" description="No late arrivals were recorded for this month." />}
        </article>
      </section>

      {trendDepartment && (
        <article className="rounded-2xl border border-slate-200 bg-white p-5">
          <h3 className="font-bold text-slate-950">Department attendance trend</h3>
          {trend.data?.items?.length ? (
            <div className="mt-5 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trend.data.items}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="date" tickLine={false} axisLine={false} />
                  <YAxis domain={[0, 1]} tickLine={false} axisLine={false} />
                  <Tooltip />
                  <Bar dataKey="attendance_rate" fill="#2563eb" radius={[4, 4, 0, 0]} name="Attendance rate" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <EmptyState title="No trend data" description="Try another department or date range." />}
        </article>
      )}
    </div>
  )
}
