import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowUpRight,
  BriefcaseBusiness,
  CalendarDays,
  ChartNoAxesCombined,
  Clock3,
  TimerReset,
  Users,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Link } from 'react-router-dom'
import { departmentSummary, departmentTrend, listAttendance, listEmployees } from '../api/domains'
import { apiErrorMessage } from '../api/client'
import { EmptyState } from '../components/EmptyState'
import { StatusBadge } from '../components/StatusBadge'
import { useAuth } from '../context/AuthContext'
import type { AttendanceRecord, UserRole } from '../types'
import { currentMonth, formatDate, formatEpoch, todayIso } from '../utils'

const chartColors = ['#2563eb', '#059669', '#d97706', '#7c3aed', '#e11d48']
const statusColors: Record<string, string> = {
  PRESENT: '#059669',
  WFH: '#2563eb',
  ON_DUTY: '#7c3aed',
  ABSENT: '#e11d48',
  LEAVE: '#d97706',
}

function shiftDate(value: string, days: number) {
  const date = new Date(`${value}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

function isValidTrendRange(from: string, to: string) {
  if (!from || !to || from > to) return false
  const days = (Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000 + 1
  return days <= 92
}

function SectionError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4">
      <p className="text-sm font-semibold text-red-800">This section could not be loaded.</p>
      <p className="mt-1 text-sm text-red-700">{apiErrorMessage(error)}</p>
      <button
        type="button"
        onClick={retry}
        className="mt-3 min-h-10 rounded-lg border border-red-200 bg-white px-3 text-sm font-semibold text-red-700 hover:bg-red-100"
      >
        Try again
      </button>
    </div>
  )
}

function CardSkeleton() {
  return (
    <div aria-label="Loading metric" className="animate-pulse rounded-2xl border border-slate-200 bg-white p-5">
      <div className="h-10 w-10 rounded-xl bg-slate-100" />
      <div className="mt-5 h-8 w-24 rounded bg-slate-100" />
      <div className="mt-2 h-4 w-32 rounded bg-slate-100" />
    </div>
  )
}

function StatCard({
  label,
  value,
  detail,
  icon: Icon,
  tone,
  to,
}: {
  label: string
  value: string | number
  detail: string
  icon: typeof Users
  tone: string
  to: string
}) {
  return (
    <Link
      to={to}
      className="group min-w-0 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:border-blue-200 hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600 sm:p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${tone}`}>
          <Icon aria-hidden="true" className="h-5 w-5" />
        </span>
        <ArrowUpRight aria-hidden="true" className="h-4 w-4 text-slate-300 transition group-hover:text-blue-600" />
      </div>
      <p className="mt-5 truncate text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">{value}</p>
      <p className="mt-1 text-sm font-semibold text-slate-700">{label}</p>
      <p className="mt-1 min-h-5 text-xs leading-5 text-slate-500">{detail}</p>
    </Link>
  )
}

function ChartSkeleton() {
  return (
    <div aria-label="Loading chart" className="flex h-64 animate-pulse items-end gap-3 px-3 pb-3 pt-8">
      {[48, 72, 56, 86, 62, 78, 44, 68].map((height, index) => (
        <div key={index} className="flex-1 rounded-t-md bg-slate-100" style={{ height: `${height}%` }} />
      ))}
    </div>
  )
}

function formatRole(role: UserRole) {
  return role === 'HR' ? 'HR' : role.charAt(0) + role.slice(1).toLowerCase()
}

export default function OverviewPage() {
  const { user } = useAuth()
  const today = todayIso()
  const isEmployee = user?.role === 'EMPLOYEE'
  const canViewOrganization = Boolean(user && user.role !== 'EMPLOYEE')
  const [department, setDepartment] = useState(user?.role === 'MANAGER' ? user.departments[0] || '' : '')
  const [fromDate, setFromDate] = useState(() => shiftDate(today, -27))
  const [toDate, setToDate] = useState(today)

  const employees = useQuery({
    queryKey: ['overview-employees', user?.role, user?.departments],
    enabled: Boolean(user),
    queryFn: () => listEmployees({ page_size: 100 }),
  })
  const attendance = useQuery({
    queryKey: ['overview-attendance', user?.role, user?.emp_code, today],
    enabled: Boolean(user),
    queryFn: () =>
      listAttendance({
        emp_code: isEmployee ? user?.emp_code || undefined : undefined,
        date_from: today,
        date_to: today,
        page_size: 100,
      }),
  })
  const summary = useQuery({
    queryKey: ['overview-department-summary', currentMonth()],
    enabled: canViewOrganization,
    queryFn: () => departmentSummary(currentMonth()),
  })
  const departmentOptions =
    user?.role === 'MANAGER'
      ? user.departments
      : summary.data?.items.map((item) => item.department) || []
  const selectedDepartment = department || departmentOptions[0] || ''
  const validRange = isValidTrendRange(fromDate, toDate)
  const trend = useQuery({
    queryKey: ['overview-department-trend', selectedDepartment, fromDate, toDate],
    enabled: canViewOrganization && Boolean(selectedDepartment) && validRange,
    queryFn: () => departmentTrend(selectedDepartment, fromDate, toDate),
  })

  const todayRecords = attendance.data?.items || []
  const todayPresent = todayRecords.filter((record) =>
    ['PRESENT', 'WFH', 'ON_DUTY'].includes(record.status),
  ).length
  const todayLate = todayRecords.filter((record) => record.late_minutes > 0).length
  const attendanceIsCapped = (attendance.data?.total || 0) > todayRecords.length
  const ownEmployee = isEmployee
    ? employees.data?.items.find((employee) => employee.emp_code === user?.emp_code)
    : undefined
  const greetingName = ownEmployee?.name || user?.username || 'there'
  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  const todayRecord = todayRecords.find((record) => record.emp_code === user?.emp_code)
  const attendanceIsError = attendance.isError
  const summaryItems = summary.data?.items || []
  const distribution = Object.entries(
    todayRecords.reduce<Record<string, number>>((counts, record) => {
      counts[record.status] = (counts[record.status] || 0) + 1
      return counts
    }, {}),
  ).map(([status, count]) => ({ status, count }))
  const dateLabel = new Intl.DateTimeFormat('en-IN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date(`${today}T00:00:00`))

  const actions = isEmployee
    ? [
        { label: 'View my attendance', to: '/attendance', icon: CalendarDays },
        { label: 'My profile', to: '/profile', icon: BriefcaseBusiness },
      ]
    : [
        { label: 'Attendance records', to: '/attendance', icon: CalendarDays },
        { label: 'View employees', to: '/employees', icon: Users },
        { label: 'Open analytics', to: '/analytics', icon: ChartNoAxesCombined },
      ]

  return (
    <div className="space-y-6 sm:space-y-7">
      <section className="relative overflow-hidden rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
        <div aria-hidden="true" className="pointer-events-none absolute -right-8 -top-20 h-64 w-64 rounded-full border-[32px] border-blue-50/80 sm:right-8 sm:top-[-8rem]" />
        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="min-w-0">
            <div className="mb-3 inline-flex items-center gap-2 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
              <CalendarDays aria-hidden="true" className="h-3.5 w-3.5" />
              {dateLabel}
            </div>
            <h2 className="text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">
              {greeting}, {greetingName}
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600 sm:text-base">
              {isEmployee
                ? 'Your attendance and working hours, all in one place.'
                : 'A clear view of today’s attendance and your workforce.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {actions.map(({ label, to, icon: Icon }) => (
              <Link
                key={to}
                to={to}
                className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 text-sm font-semibold text-slate-700 shadow-sm transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700 sm:px-4"
              >
                <Icon aria-hidden="true" className="h-4 w-4" />
                {label}
              </Link>
            ))}
          </div>
        </div>
      </section>

      {employees.isError && (
        <SectionError error={employees.error} retry={() => void employees.refetch()} />
      )}
      {attendanceIsCapped && (
        <p className="rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-800">
          Today’s list contains more than 100 records. Summary counts below are unavailable for this
          partial page; open Attendance for the full, paginated records.
        </p>
      )}

      <section aria-label="Attendance metrics" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {employees.isLoading || attendance.isLoading ? (
          Array.from({ length: isEmployee ? 3 : 3 }, (_, index) => <CardSkeleton key={index} />)
        ) : isEmployee ? (
          <>
            <StatCard
              label="Today's status"
              value={attendance.isError ? 'Unavailable' : todayRecord?.status?.replace('_', ' ') || 'No record'}
              detail={
                attendance.isError
                  ? 'Could not load today’s attendance'
                  : todayRecord
                    ? 'Recorded attendance status'
                    : 'No attendance record is available'
              }
              icon={CalendarDays}
              tone="bg-blue-50 text-blue-700"
              to="/attendance"
            />
            <StatCard
              label="Working hours"
              value={attendance.isError || todayRecord?.work_hours == null ? '—' : `${todayRecord.work_hours.toFixed(2)}h`}
              detail={
                todayRecord?.punch_in && !todayRecord.punch_out
                  ? `Punched in at ${formatEpoch(todayRecord.punch_in)}`
                  : 'Calculated from recorded punches'
              }
              icon={Clock3}
              tone="bg-emerald-50 text-emerald-700"
              to="/attendance"
            />
            <StatCard
              label="Late minutes"
              value={attendance.isError ? '—' : todayRecord?.late_minutes ?? '—'}
              detail={todayRecord ? 'Based on your recorded punch-in' : 'Available when a record exists'}
              icon={TimerReset}
              tone="bg-amber-50 text-amber-700"
              to="/attendance"
            />
          </>
        ) : (
          <>
            <StatCard
              label={user?.role === 'MANAGER' ? 'Team members' : 'Employees'}
              value={employees.data?.total ?? '—'}
              detail={user?.role === 'MANAGER' ? 'In your authorized departments' : 'Employee records in the directory'}
              icon={Users}
              tone="bg-blue-50 text-blue-700"
              to="/employees"
            />
            <StatCard
              label="Present today"
              value={attendanceIsError || attendanceIsCapped ? '—' : todayPresent}
              detail={attendanceIsCapped ? 'Open Attendance for complete records' : 'Recorded present, WFH, or on-duty'}
              icon={CalendarDays}
              tone="bg-emerald-50 text-emerald-700"
              to="/attendance"
            />
            <StatCard
              label="Late today"
              value={attendanceIsError || attendanceIsCapped ? '—' : todayLate}
              detail={attendanceIsCapped ? 'Open Attendance for complete records' : 'Records with late minutes'}
              icon={TimerReset}
              tone="bg-amber-50 text-amber-700"
              to="/attendance"
            />
          </>
        )}
      </section>

      {attendanceIsError && (
        <SectionError error={attendance.error} retry={() => void attendance.refetch()} />
      )}

      {canViewOrganization && (
        <>
          <section className="grid gap-5 xl:grid-cols-[1.4fr_1fr]">
            <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
              <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h3 className="font-bold text-slate-950">Attendance trend</h3>
                  <p className="mt-1 text-sm text-slate-500">
                    Daily recorded attendance rate and 7-day moving average
                  </p>
                </div>
                <label className="w-full sm:w-52">
                  <span className="mb-1 block text-xs font-semibold text-slate-500">Department</span>
                  <select
                    value={selectedDepartment}
                    onChange={(event) => setDepartment(event.target.value)}
                    disabled={!departmentOptions.length}
                    className="min-h-11 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
                  >
                    {departmentOptions.length ? (
                      departmentOptions.map((option) => (
                        <option key={option} value={option}>{option}</option>
                      ))
                    ) : (
                      <option value="">No departments available</option>
                    )}
                  </select>
                </label>
              </div>
              <div className="mb-4 grid grid-cols-1 gap-3 min-[380px]:grid-cols-2">
                <label>
                  <span className="mb-1 block text-xs font-semibold text-slate-500">From</span>
                  <input
                    type="date"
                    value={fromDate}
                    max={toDate || today}
                    onChange={(event) => setFromDate(event.target.value)}
                    className="min-h-11 w-full rounded-lg border border-slate-200 px-3 text-sm"
                  />
                </label>
                <label>
                  <span className="mb-1 block text-xs font-semibold text-slate-500">To</span>
                  <input
                    type="date"
                    value={toDate}
                    min={fromDate}
                    max={today}
                    onChange={(event) => setToDate(event.target.value)}
                    className="min-h-11 w-full rounded-lg border border-slate-200 px-3 text-sm"
                  />
                </label>
              </div>
              {!selectedDepartment ? (
                <EmptyState
                  title="No departments available"
                  description="No department options are available for the current access scope."
                  actionLabel="View employees"
                  actionTo="/employees"
                />
              ) : !validRange ? (
                <EmptyState title="Choose a valid date range" description="Select an ordered range of up to 92 days." />
              ) : trend.isLoading ? (
                <ChartSkeleton />
              ) : trend.isError ? (
                <SectionError error={trend.error} retry={() => void trend.refetch()} />
              ) : trend.data?.items.length ? (
                <div className="h-64 min-w-0 sm:h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trend.data.items} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                      <CartesianGrid stroke="#eef2f7" vertical={false} />
                      <XAxis dataKey="date" tickLine={false} axisLine={false} tick={{ fill: '#64748b', fontSize: 11 }} minTickGap={24} />
                      <YAxis
                        domain={[0, 1]}
                        tickFormatter={(value: number) => `${Math.round(value * 100)}%`}
                        tickLine={false}
                        axisLine={false}
                        tick={{ fill: '#64748b', fontSize: 11 }}
                        width={42}
                      />
                      <Tooltip
                        formatter={(value) => [value == null ? 'No data' : `${(Number(value) * 100).toFixed(1)}%`]}
                        labelFormatter={(label) => formatDate(String(label))}
                      />
                      <Legend />
                      <Line type="monotone" dataKey="attendance_rate" name="Daily rate" stroke="#2563eb" strokeWidth={2.5} dot={false} connectNulls={false} />
                      <Line type="monotone" dataKey="moving_avg_7d" name="7-day average" stroke="#0f766e" strokeWidth={2} strokeDasharray="5 5" dot={false} connectNulls={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No trend data for this period"
                  description="The selected department has no attendance observations in this date range."
                  actionLabel="View attendance"
                  actionTo="/attendance"
                />
              )}
            </article>

            <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
              <div className="mb-2">
                <h3 className="font-bold text-slate-950">Today’s recorded status mix</h3>
                <p className="mt-1 text-sm text-slate-500">
                  Only statuses present in today’s attendance records
                </p>
              </div>
              {attendance.isLoading ? (
                <ChartSkeleton />
              ) : attendanceIsError ? (
                <SectionError error={attendance.error} retry={() => void attendance.refetch()} />
              ) : distribution.length ? (
                <>
                  <div className="h-52">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={distribution} dataKey="count" nameKey="status" innerRadius={56} outerRadius={82} paddingAngle={3}>
                          {distribution.map((item) => (
                            <Cell key={item.status} fill={statusColors[item.status] || '#64748b'} />
                          ))}
                        </Pie>
                        <Tooltip />
                        <Legend verticalAlign="bottom" height={32} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  {attendanceIsCapped && (
                    <p className="text-center text-xs text-amber-700">Distribution is based on the first 100 records.</p>
                  )}
                </>
              ) : (
                <EmptyState
                  title="No attendance recorded today"
                  description="This chart will show only categories explicitly present in attendance records."
                  actionLabel="Open attendance"
                  actionTo="/attendance"
                />
              )}
            </article>
          </section>

          <section className="grid gap-5 xl:grid-cols-[1.15fr_0.85fr]">
            <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
              <div className="mb-4 flex items-start justify-between gap-3">
                <div>
                  <h3 className="font-bold text-slate-950">Department comparison</h3>
                  <p className="mt-1 text-sm text-slate-500">Current-month counts from department analytics</p>
                </div>
                <Link to="/analytics" className="inline-flex min-h-10 shrink-0 items-center gap-1 rounded-lg px-2 text-sm font-semibold text-blue-700 hover:bg-blue-50">
                  Details <ArrowUpRight aria-hidden="true" className="h-4 w-4" />
                </Link>
              </div>
              {summary.isLoading ? (
                <ChartSkeleton />
              ) : summary.isError ? (
                <SectionError error={summary.error} retry={() => void summary.refetch()} />
              ) : summaryItems.length ? (
                <div className="h-64 min-w-0 sm:h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={summaryItems} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                      <CartesianGrid stroke="#eef2f7" vertical={false} />
                      <XAxis dataKey="department" tickLine={false} axisLine={false} tick={{ fill: '#64748b', fontSize: 11 }} />
                      <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: '#64748b', fontSize: 11 }} width={42} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="present_days" name="Present days" fill={chartColors[0]} radius={[5, 5, 0, 0]} />
                      <Bar dataKey="late_count" name="Late records" fill={chartColors[2]} radius={[5, 5, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  title="No department data this month"
                  description="Department comparisons appear when the API has summary records."
                  actionLabel="View employees"
                  actionTo="/employees"
                />
              )}
            </article>

            <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
              <div className="mb-4 flex items-start justify-between gap-3">
                <div>
                  <h3 className="font-bold text-slate-950">Today’s attendance activity</h3>
                  <p className="mt-1 text-sm text-slate-500">Authorized attendance records for today</p>
                </div>
                <Link to="/attendance" className="inline-flex min-h-10 shrink-0 items-center gap-1 rounded-lg px-2 text-sm font-semibold text-blue-700 hover:bg-blue-50">
                  All records <ArrowUpRight aria-hidden="true" className="h-4 w-4" />
                </Link>
              </div>
              {attendance.isLoading ? (
                <div className="space-y-3">
                  {[0, 1, 2].map((item) => <div key={item} className="h-16 animate-pulse rounded-xl bg-slate-100" />)}
                </div>
              ) : attendanceIsError ? (
                <SectionError error={attendance.error} retry={() => void attendance.refetch()} />
              ) : todayRecords.length ? (
                <>
                  <div className="hidden overflow-x-auto sm:block">
                    <table className="w-full text-left">
                      <thead className="text-xs font-semibold text-slate-500">
                        <tr>
                          <th className="pb-3 pr-3">Employee</th>
                          <th className="pb-3 pr-3">Status</th>
                          <th className="pb-3 text-right">Hours</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {todayRecords.slice(0, 6).map((record) => (
                          <AttendanceRow key={`${record.emp_code}-${record.date}`} record={record} />
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="space-y-3 sm:hidden">
                    {todayRecords.slice(0, 5).map((record) => (
                      <AttendanceCard key={`${record.emp_code}-${record.date}`} record={record} />
                    ))}
                  </div>
                </>
              ) : (
                <EmptyState
                  title="No attendance activity today"
                  description="Recent entries will appear here after attendance is recorded."
                  actionLabel="Open attendance"
                  actionTo="/attendance"
                />
              )}
            </article>
          </section>
        </>
      )}

      {isEmployee && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="font-bold text-slate-950">Your attendance today</h3>
              <p className="mt-1 text-sm text-slate-500">
                {attendance.isLoading
                  ? 'Loading your attendance record…'
                  : attendance.isError
                    ? 'Your attendance record could not be loaded.'
                    : todayRecord
                    ? `${todayRecord.punch_in ? `Punched in at ${formatEpoch(todayRecord.punch_in)}` : 'No punch-in time recorded'}${todayRecord.punch_out ? ` · Punched out at ${formatEpoch(todayRecord.punch_out)}` : ''}`
                    : 'No attendance record is available for today.'}
              </p>
            </div>
            {todayRecord && <StatusBadge status={todayRecord.status} />}
          </div>
          <div className="mt-5 flex flex-wrap gap-2">
            <Link to="/attendance" className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700">
              <CalendarDays aria-hidden="true" className="h-4 w-4" /> Attendance history
            </Link>
          </div>
        </section>
      )}

      <p className="text-center text-xs text-slate-400">
        {canViewOrganization
          ? `Showing ${formatRole(user!.role)} access · no absence is inferred from missing records`
          : 'Personal attendance data is limited to your linked employee account'}
      </p>
    </div>
  )
}

function AttendanceRow({ record }: { record: AttendanceRecord }) {
  return (
    <tr>
      <td className="py-3 pr-3">
        <p className="text-sm font-semibold text-slate-800">{record.emp_code}</p>
        <p className="text-xs text-slate-500">{formatDate(record.date)}</p>
      </td>
      <td className="py-3 pr-3"><StatusBadge status={record.status} /></td>
      <td className="py-3 text-right text-sm font-medium text-slate-700">
        {record.work_hours == null ? '—' : `${record.work_hours.toFixed(2)}h`}
      </td>
    </tr>
  )
}

function AttendanceCard({ record }: { record: AttendanceRecord }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 p-3">
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-slate-800">{record.emp_code}</p>
        <p className="mt-1 text-xs text-slate-500">
          {formatDate(record.date)} · {record.work_hours == null ? 'Hours not available' : `${record.work_hours.toFixed(2)} hours`}
        </p>
      </div>
      <StatusBadge status={record.status} />
    </div>
  )
}
