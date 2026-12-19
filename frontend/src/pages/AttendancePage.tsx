import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock3, LogIn, LogOut } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { listAttendance, punchIn, punchOut } from '../api/domains'
import { apiErrorMessage } from '../api/client'
import { formatEpoch, todayIso } from '../utils'
import { LoadingBlock } from '../components/Loading'
import { EmptyState } from '../components/EmptyState'
import { StatusBadge } from '../components/StatusBadge'
import { Toast } from '../components/Toast'

export default function AttendancePage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null)
  const [filters, setFilters] = useState({
    emp_code: user?.role === 'EMPLOYEE' ? user.emp_code || '' : '',
    date_from: todayIso(),
    date_to: todayIso(),
    status: '',
  })
  const attendance = useQuery({
    queryKey: ['attendance', filters],
    queryFn: () =>
      listAttendance({
        emp_code: filters.emp_code || undefined,
        date_from: filters.date_from || undefined,
        date_to: filters.date_to || undefined,
        status: filters.status || undefined,
        page_size: 100,
      }),
  })

  const punchMutation = useMutation({
    mutationFn: (direction: 'in' | 'out') => {
      if (!user?.emp_code) throw new Error('Employee identity is not linked.')
      return direction === 'in'
        ? punchIn(user.emp_code)
        : punchOut(user.emp_code)
    },
    onSuccess: () => {
      setToast({ message: 'Attendance updated successfully.', type: 'success' })
      queryClient.invalidateQueries({ queryKey: ['attendance'] })
    },
    onError: (error) => setToast({ message: apiErrorMessage(error), type: 'error' }),
  })

  if (attendance.isLoading) return <LoadingBlock label="Loading attendance..." />

  const todayRecord = attendance.data?.items.find((record) => record.date === todayIso())

  return (
    <div className="space-y-6">
      {toast && <Toast message={toast.message} type={toast.type} />}
      {user?.role === 'EMPLOYEE' && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Today's attendance</p>
              <div className="mt-2 flex items-center gap-3">
                {todayRecord ? <StatusBadge status={todayRecord.status} /> : <StatusBadge status="ABSENT" />}
                {todayRecord?.punch_in && (
                  <span className="flex items-center gap-1 text-sm text-slate-600">
                    <Clock3 className="h-4 w-4" />
                    In {formatEpoch(todayRecord.punch_in)}
                  </span>
                )}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => punchMutation.mutate('in')}
                disabled={punchMutation.isPending || Boolean(todayRecord?.punch_in)}
                className="flex h-11 items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white disabled:opacity-50"
              >
                <LogIn className="h-4 w-4" /> Punch in
              </button>
              <button
                type="button"
                onClick={() => punchMutation.mutate('out')}
                disabled={punchMutation.isPending || !todayRecord?.punch_in || Boolean(todayRecord.punch_out)}
                className="flex h-11 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700 disabled:opacity-50"
              >
                <LogOut className="h-4 w-4" /> Punch out
              </button>
            </div>
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="grid gap-3 md:grid-cols-4">
          {user?.role !== 'EMPLOYEE' && (
            <label>
              <span className="mb-1 block text-xs font-semibold text-slate-500">Employee code</span>
              <input
                value={filters.emp_code}
                onChange={(event) => setFilters((value) => ({ ...value, emp_code: event.target.value }))}
                className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
                placeholder="EMP0001"
              />
            </label>
          )}
          <label>
            <span className="mb-1 block text-xs font-semibold text-slate-500">From</span>
            <input
              type="date"
              value={filters.date_from}
              onChange={(event) => setFilters((value) => ({ ...value, date_from: event.target.value }))}
              className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
            />
          </label>
          <label>
            <span className="mb-1 block text-xs font-semibold text-slate-500">To</span>
            <input
              type="date"
              value={filters.date_to}
              onChange={(event) => setFilters((value) => ({ ...value, date_to: event.target.value }))}
              className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
            />
          </label>
          <label>
            <span className="mb-1 block text-xs font-semibold text-slate-500">Status</span>
            <select
              value={filters.status}
              onChange={(event) => setFilters((value) => ({ ...value, status: event.target.value }))}
              className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
            >
              <option value="">All statuses</option>
              <option value="PRESENT">Present</option>
              <option value="WFH">WFH</option>
              <option value="ON_DUTY">On duty</option>
              <option value="ABSENT">Absent</option>
              <option value="LEAVE">Leave</option>
            </select>
          </label>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white shadow-sm">
        {attendance.data?.items.length ? (
          <>
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-left">
                <thead className="border-b border-slate-100 bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Employee</th>
                    <th className="px-5 py-3">Date</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3">Punch in</th>
                    <th className="px-5 py-3">Punch out</th>
                    <th className="px-5 py-3">Work hours</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {attendance.data.items.map((record) => (
                    <tr key={`${record.emp_code}-${record.date}`}>
                      <td className="px-5 py-4 font-semibold text-slate-900">{record.emp_code}</td>
                      <td className="px-5 py-4 text-sm text-slate-600">{record.date}</td>
                      <td className="px-5 py-4"><StatusBadge status={record.status} /></td>
                      <td className="px-5 py-4 text-sm text-slate-600">{formatEpoch(record.punch_in)}</td>
                      <td className="px-5 py-4 text-sm text-slate-600">{formatEpoch(record.punch_out)}</td>
                      <td className="px-5 py-4 text-sm text-slate-600">{record.work_hours ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="grid gap-3 p-4 md:hidden">
              {attendance.data.items.map((record) => (
                <article key={`${record.emp_code}-${record.date}`} className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between">
                    <p className="font-semibold text-slate-900">{record.emp_code}</p>
                    <StatusBadge status={record.status} />
                  </div>
                  <p className="mt-2 text-sm text-slate-500">{record.date}</p>
                  <p className="mt-3 text-sm text-slate-700">
                    {formatEpoch(record.punch_in)} – {formatEpoch(record.punch_out)}
                  </p>
                </article>
              ))}
            </div>
          </>
        ) : (
          <EmptyState title="No attendance records" description="Try changing the filters or date range." />
        )}
      </section>
    </div>
  )
}
