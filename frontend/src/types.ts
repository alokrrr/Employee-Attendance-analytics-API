export type UserRole = 'EMPLOYEE' | 'MANAGER' | 'HR' | 'ADMIN'

export interface AuthUser {
  username: string
  role: UserRole
  emp_code: string | null
  departments: string[]
}

export interface LoginResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
}

export interface Employee {
  emp_code: string
  name: string
  email: string
  department: string
  shift_start: string
  shift_end: string
  joined_on: string
  created_at?: number
}

export interface AttendanceRecord {
  emp_code: string
  date: string
  status: 'PRESENT' | 'ABSENT' | 'LEAVE' | 'WFH' | 'ON_DUTY'
  punch_in: number | null
  punch_out: number | null
  work_hours: number | null
  late_minutes: number
  overtime_minutes: number
  half_day: boolean
  history: Array<{
    at: number
    by: string
    reason: string
    changes: Record<string, { from: unknown; to: unknown }>
  }>
}

export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
