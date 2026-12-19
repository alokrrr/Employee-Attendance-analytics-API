import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Search } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { createEmployee, listEmployees } from '../api/domains'
import { apiErrorMessage } from '../api/client'
import { LoadingBlock } from '../components/Loading'
import { EmptyState } from '../components/EmptyState'
import { Toast } from '../components/Toast'

const employeeSchema = z.object({
  emp_code: z.string().regex(/^EMP\d{4,6}$/),
  name: z.string().min(1).max(100),
  email: z.string().email(),
  department: z.string().min(1).max(50),
  shift_start: z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/),
  shift_end: z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/),
  joined_on: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
})

type EmployeeForm = z.infer<typeof employeeSchema>

export default function EmployeesPage() {
  const [search, setSearch] = useState('')
  const [department, setDepartment] = useState('')
  const [open, setOpen] = useState(false)
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null)
  const queryClient = useQueryClient()
  const employees = useQuery({
    queryKey: ['employees', department],
    queryFn: () => listEmployees({ department: department || undefined, page_size: 100 }),
  })
  const form = useForm<EmployeeForm>({
    resolver: zodResolver(employeeSchema),
    defaultValues: { shift_start: '09:30', shift_end: '18:30' },
  })
  const createMutation = useMutation({
    mutationFn: createEmployee,
    onSuccess: () => {
      setToast({ message: 'Employee created successfully.', type: 'success' })
      setOpen(false)
      form.reset({ shift_start: '09:30', shift_end: '18:30' })
      queryClient.invalidateQueries({ queryKey: ['employees'] })
    },
    onError: (error) => setToast({ message: apiErrorMessage(error), type: 'error' }),
  })

  if (employees.isLoading) return <LoadingBlock label="Loading employees..." />
  const filtered = (employees.data?.items || []).filter((employee) => {
    const term = search.trim().toLowerCase()
    return !term || employee.name.toLowerCase().includes(term) || employee.emp_code.toLowerCase().includes(term)
  })

  return (
    <div className="space-y-6">
      {toast && <Toast message={toast.message} type={toast.type} />}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-950">Employees</h2>
          <p className="mt-1 text-sm text-slate-500">{employees.data?.total ?? 0} employee records</p>
        </div>
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="flex h-10 items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white"
        >
          <Plus className="h-4 w-4" /> Add employee
        </button>
      </div>

      <section className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-2">
        <label className="relative">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search name or code"
            className="h-10 w-full rounded-lg border border-slate-200 pl-9 pr-3 text-sm"
          />
        </label>
        <input
          value={department}
          onChange={(event) => setDepartment(event.target.value)}
          placeholder="Department filter"
          className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
        />
      </section>

      {filtered.length ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((employee) => (
            <article key={employee.emp_code} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-full bg-blue-50 text-sm font-bold text-blue-700">
                  {employee.name.slice(0, 1).toUpperCase()}
                </div>
                <div>
                  <h3 className="font-semibold text-slate-950">{employee.name}</h3>
                  <p className="text-xs text-slate-500">{employee.emp_code}</p>
                </div>
              </div>
              <dl className="mt-5 grid grid-cols-2 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-slate-400">Department</dt>
                  <dd className="mt-1 font-medium text-slate-700">{employee.department}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-400">Joined</dt>
                  <dd className="mt-1 font-medium text-slate-700">{employee.joined_on}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-xs text-slate-400">Email</dt>
                  <dd className="mt-1 truncate font-medium text-slate-700">{employee.email}</dd>
                </div>
              </dl>
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="No employees found" description="Try clearing search or department filters." />
      )}

      {open && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/40 p-0 sm:items-center sm:p-4">
          <div className="max-h-[90vh] w-full overflow-y-auto rounded-t-2xl bg-white p-5 shadow-xl sm:max-w-lg sm:rounded-2xl">
            <div className="mb-5 flex items-center justify-between">
              <h3 className="text-lg font-bold text-slate-950">Add employee</h3>
              <button type="button" onClick={() => setOpen(false)} className="text-sm text-slate-500">Close</button>
            </div>
            <form onSubmit={form.handleSubmit((values) => createMutation.mutate(values))} className="grid gap-4 sm:grid-cols-2">
              {(['emp_code', 'name', 'email', 'department', 'shift_start', 'shift_end', 'joined_on'] as const).map((field) => (
                <label key={field} className={field === 'email' || field === 'department' ? 'sm:col-span-2' : ''}>
                  <span className="mb-1 block text-xs font-semibold capitalize text-slate-600">{field.replace('_', ' ')}</span>
                  <input
                    {...form.register(field)}
                    type={field === 'joined_on' ? 'date' : field === 'shift_start' || field === 'shift_end' ? 'time' : 'text'}
                    className="h-10 w-full rounded-lg border border-slate-200 px-3 text-sm"
                  />
                  {form.formState.errors[field] && (
                    <p className="mt-1 text-xs text-red-600">{form.formState.errors[field]?.message}</p>
                  )}
                </label>
              ))}
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="h-11 rounded-xl bg-blue-600 text-sm font-semibold text-white sm:col-span-2"
              >
                {createMutation.isPending ? 'Creating...' : 'Create employee'}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
