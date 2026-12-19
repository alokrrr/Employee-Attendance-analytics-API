import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { useAuth } from '../context/AuthContext'
import { listAttendance, regularize } from '../api/domains'
import { apiErrorMessage } from '../api/client'
import { todayIso } from '../utils'
import { LoadingBlock } from '../components/Loading'
import { Toast } from '../components/Toast'

const schema = z.object({
  emp_code: z.string().min(1, 'Employee code is required'),
  date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  status: z.enum(['PRESENT', 'ABSENT', 'LEAVE', 'WFH', 'ON_DUTY']),
  reason: z.string().min(5).max(200),
})

type FormValues = z.infer<typeof schema>

export default function RegularizationPage() {
  const { user } = useAuth()
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null)
  const [lookup, setLookup] = useState({
    emp_code: user?.emp_code || '',
    date: todayIso(),
  })
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      emp_code: user?.emp_code || '',
      date: todayIso(),
      status: 'PRESENT',
      reason: '',
    },
  })
  const recordQuery = useQuery({
    queryKey: ['regularization-record', lookup.emp_code, lookup.date],
    enabled: Boolean(lookup.emp_code && lookup.date),
    queryFn: () =>
      listAttendance({
        emp_code: lookup.emp_code,
        date_from: lookup.date,
        date_to: lookup.date,
        page_size: 100,
      }),
  })
  const mutation = useMutation({
    mutationFn: (values: FormValues) =>
      regularize(values.emp_code, values.date, {
        status: values.status,
        reason: values.reason,
      }),
    onSuccess: () => {
      setToast({ message: 'Attendance regularization submitted successfully.', type: 'success' })
      recordQuery.refetch()
    },
    onError: (error) => setToast({ message: apiErrorMessage(error), type: 'error' }),
  })

  const record = recordQuery.data?.items[0]

  return (
    <div className="grid gap-6 xl:grid-cols-[0.85fr_1.15fr]">
      {toast && <div className="xl:col-span-2"><Toast message={toast.message} type={toast.type} /></div>}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-bold text-slate-950">Regularize attendance</h2>
        <p className="mt-1 text-sm text-slate-500">Submit an audited attendance correction.</p>
        <form onSubmit={form.handleSubmit((values) => mutation.mutate(values))} className="mt-5 space-y-4">
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-slate-600">Employee code</span>
            <input
              {...form.register('emp_code')}
              onChange={(event) => {
                form.setValue('emp_code', event.target.value)
                setLookup((value) => ({ ...value, emp_code: event.target.value }))
              }}
              className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
              placeholder="EMP0001"
              disabled={user?.role === 'EMPLOYEE'}
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-slate-600">Attendance date</span>
            <input
              type="date"
              {...form.register('date')}
              onChange={(event) => {
                form.setValue('date', event.target.value)
                setLookup((value) => ({ ...value, date: event.target.value }))
              }}
              className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-slate-600">Status</span>
            <select {...form.register('status')} className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm">
              <option value="PRESENT">Present</option>
              <option value="WFH">WFH</option>
              <option value="ON_DUTY">On duty</option>
              <option value="ABSENT">Absent</option>
              <option value="LEAVE">Leave</option>
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-semibold text-slate-600">Reason</span>
            <textarea
              {...form.register('reason')}
              rows={4}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              placeholder="Explain the correction"
            />
            {form.formState.errors.reason && (
              <p className="mt-1 text-xs text-red-600">{form.formState.errors.reason.message}</p>
            )}
          </label>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="h-11 w-full rounded-xl bg-blue-600 text-sm font-semibold text-white disabled:opacity-60"
          >
            {mutation.isPending ? 'Submitting...' : 'Submit correction'}
          </button>
        </form>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-bold text-slate-950">Record review</h2>
        {recordQuery.isLoading ? (
          <LoadingBlock label="Loading record..." />
        ) : record ? (
          <div className="mt-5 space-y-4">
            <dl className="grid grid-cols-2 gap-4 text-sm">
              <div><dt className="text-xs text-slate-400">Status</dt><dd className="mt-1 font-semibold">{record.status}</dd></div>
              <div><dt className="text-xs text-slate-400">Work hours</dt><dd className="mt-1 font-semibold">{record.work_hours ?? '—'}</dd></div>
              <div><dt className="text-xs text-slate-400">Late minutes</dt><dd className="mt-1 font-semibold">{record.late_minutes}</dd></div>
              <div><dt className="text-xs text-slate-400">Overtime</dt><dd className="mt-1 font-semibold">{record.overtime_minutes}</dd></div>
            </dl>
            <div>
              <p className="mb-2 text-sm font-semibold text-slate-900">Audit history</p>
              {record.history.length ? (
                <div className="space-y-2">
                  {record.history.map((entry, index) => (
                    <div key={`${entry.at}-${index}`} className="rounded-xl border border-slate-100 p-3 text-sm">
                      <p className="font-semibold text-slate-800">{entry.reason}</p>
                      <p className="mt-1 text-xs text-slate-500">By {entry.by}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-slate-500">No manual corrections have been recorded.</p>
              )}
            </div>
          </div>
        ) : (
          <p className="mt-5 text-sm text-slate-500">No attendance record found for this employee and date.</p>
        )}
      </section>
    </div>
  )
}
