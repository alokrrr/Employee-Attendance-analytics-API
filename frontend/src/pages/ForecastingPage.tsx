import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { forecast, mlStatus } from '../api/domains'
import { EmptyState } from '../components/EmptyState'
import { LoadingBlock } from '../components/Loading'

export default function ForecastingPage() {
  const [department, setDepartment] = useState('Engineering')
  const [horizon, setHorizon] = useState(7)
  const status = useQuery({ queryKey: ['ml-status'], queryFn: mlStatus })
  const forecastQuery = useQuery({
    queryKey: ['forecast', department, horizon],
    queryFn: () => forecast(department, horizon),
    enabled:
      status.data?.models?.attendance_forecast?.status === 'READY' &&
      Boolean(department),
  })

  if (status.isLoading) return <LoadingBlock label="Checking ML model status..." />

  const modelReady =
    status.data?.models?.attendance_forecast?.status === 'READY'

  return (
    <div className="space-y-6">
      <section className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-2">
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">Department</span>
          <input value={department} onChange={(event) => setDepartment(event.target.value)} className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm" />
        </label>
        <label>
          <span className="mb-1 block text-xs font-semibold text-slate-500">Forecast horizon</span>
          <select value={horizon} onChange={(event) => setHorizon(Number(event.target.value))} className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm">
            {[7, 14].map((value) => <option key={value} value={value}>{value} days</option>)}
          </select>
        </label>
      </section>

      {!modelReady ? (
        <EmptyState
          title="Production model not ready"
          description="Real-data forecasting and artifact approval are pending. No synthetic values are being shown."
        />
      ) : forecastQuery.isLoading ? (
        <LoadingBlock label="Generating forecast..." />
      ) : forecastQuery.data?.forecast?.length ? (
        <section className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="mb-5">
            <h2 className="font-bold text-slate-950">{department} forecast</h2>
            <p className="mt-1 text-sm text-slate-500">
              Estimated department-level observed punch-in counts. This is not guaranteed workforce availability.
            </p>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecastQuery.data.forecast}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tickLine={false} axisLine={false} />
                <YAxis tickLine={false} axisLine={false} />
                <Tooltip />
                <Line type="monotone" dataKey="predicted_count" stroke="#2563eb" strokeWidth={3} dot={{ r: 3 }} name="Predicted punch-ins" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      ) : (
        <EmptyState title="No forecast available" description="The model returned no forecast values." />
      )}
    </div>
  )
}
