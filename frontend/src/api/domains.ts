import { api } from './client'
import type { AttendanceRecord, Employee, Paginated } from '../types'

export interface EmployeeInput {
  emp_code: string
  name: string
  email: string
  department: string
  shift_start?: string
  shift_end?: string
  joined_on: string
}

export async function listEmployees(params?: { department?: string; page?: number; page_size?: number }) {
  const { data } = await api.get<Paginated<Employee>>('/v1/employees', { params })
  return data
}

export async function createEmployee(input: EmployeeInput) {
  const { data } = await api.post<Employee>('/v1/employees', input)
  return data
}

export async function listAttendance(params?: {
  emp_code?: string
  date_from?: string
  date_to?: string
  status?: string
  page?: number
  page_size?: number
}) {
  const { data } = await api.get<Paginated<AttendanceRecord>>('/v1/attendance', { params })
  return data
}

export async function punchIn(emp_code: string, punched_at?: number) {
  const { data } = await api.post<AttendanceRecord>('/v1/attendance/punch-in', {
    emp_code,
    punched_at,
  })
  return data
}

export async function punchOut(emp_code: string, punched_at?: number) {
  const { data } = await api.post<AttendanceRecord>('/v1/attendance/punch-out', {
    emp_code,
    punched_at,
  })
  return data
}

export async function regularize(
  emp_code: string,
  date: string,
  input: {
    status?: string
    punch_in?: number
    punch_out?: number
    reason: string
  },
) {
  const { data } = await api.patch<AttendanceRecord>(
    `/v1/attendance/${emp_code}/${date}`,
    input,
  )
  return data
}

export async function departmentSummary(month: string, department?: string) {
  const { data } = await api.get('/v1/analytics/departments/summary', {
    params: { month, department },
  })
  return data as {
    month: string
    items: Array<{
      department: string
      headcount: number
      present_days: number
      avg_work_hours: number | null
      late_count: number
      total_late_minutes: number
      leave_count: number
      on_duty_count: number
    }>
  }
}

export async function monthlySummary(emp_code: string, month: string) {
  const { data } = await api.get(
    `/v1/analytics/employees/${emp_code}/monthly`,
    { params: { month } },
  )
  return data
}

export async function leaderboard(month: string, limit = 10, department?: string) {
  const { data } = await api.get('/v1/analytics/leaderboard/late', {
    params: { month, limit, department },
  })
  return data
}

export interface DepartmentTrendPoint {
  date: string
  is_working_day: boolean
  headcount: number
  present_count: number
  late_count: number
  attendance_rate: number | null
  moving_avg_7d: number | null
}

export async function departmentTrend(
  department: string,
  fromDate: string,
  toDate: string,
) {
  const { data } = await api.get(
    `/v1/analytics/departments/${encodeURIComponent(department)}/trend`,
    { params: { from: fromDate, to: toDate } },
  )
  return data as { department: string; items: DepartmentTrendPoint[] }
}

export async function mlStatus() {
  const { data } = await api.get('/v1/ml/status')
  return data
}

export async function forecast(department: string, horizonDays = 7) {
  const { data } = await api.get('/v1/ml/attendance-forecast', {
    params: { department, horizon_days: horizonDays },
  })
  return data
}

export async function anomalies(params: {
  department?: string
  start_date: string
  end_date: string
  anomaly_type?: string
  limit?: number
}) {
  const { data } = await api.get('/v1/ml/attendance-anomalies', { params })
  return data
}
