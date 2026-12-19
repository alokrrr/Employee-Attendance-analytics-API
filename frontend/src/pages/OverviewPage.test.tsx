import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import OverviewPage from './OverviewPage'
import { useAuth } from '../context/AuthContext'
import { departmentSummary, departmentTrend, listAttendance, listEmployees } from '../api/domains'
import type { AttendanceRecord, AuthUser, Employee } from '../types'

vi.mock('../context/AuthContext', () => ({ useAuth: vi.fn() }))
vi.mock('../api/domains', () => ({
  departmentSummary: vi.fn(),
  departmentTrend: vi.fn(),
  listAttendance: vi.fn(),
  listEmployees: vi.fn(),
}))

const employee: Employee = {
  emp_code: 'EMP1001',
  name: 'Avery Employee',
  email: 'avery@example.test',
  department: 'Engineering',
  shift_start: '09:30',
  shift_end: '18:30',
  joined_on: '2024-01-01',
}

const attendanceRecord: AttendanceRecord = {
  emp_code: 'EMP1001',
  date: '2026-12-19',
  status: 'PRESENT',
  punch_in: 1_766_113_200_000,
  punch_out: 1_766_145_600_000,
  work_hours: 9,
  late_minutes: 0,
  overtime_minutes: 0,
  half_day: false,
  history: [],
}

function renderOverview() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/attendance" element={<p>Attendance destination</p>} />
          <Route path="/employees" element={<p>Employees destination</p>} />
          <Route path="/analytics" element={<p>Analytics destination</p>} />
          <Route path="/profile" element={<p>Profile destination</p>} />
          <Route path="/regularization" element={<p>Regularization destination</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('overview dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(listEmployees).mockResolvedValue({
      items: [employee],
      total: 1,
      page: 1,
      page_size: 100,
    })
    vi.mocked(listAttendance).mockResolvedValue({
      items: [attendanceRecord],
      total: 1,
      page: 1,
      page_size: 100,
    })
    vi.mocked(departmentSummary).mockResolvedValue({
      month: '2026-12',
      items: [
        {
          department: 'Engineering',
          headcount: 8,
          present_days: 143,
          avg_work_hours: 8.5,
          late_count: 3,
          total_late_minutes: 42,
          leave_count: 2,
          on_duty_count: 1,
        },
      ],
    })
    vi.mocked(departmentTrend).mockResolvedValue({
      department: 'Engineering',
      items: [
        {
          date: '2026-12-19',
          is_working_day: true,
          headcount: 8,
          present_count: 7,
          late_count: 1,
          attendance_rate: 0.875,
          moving_avg_7d: 0.88,
        },
      ],
    })
  })

  test('shows a linked employee their own name and attendance without requesting organization analytics', async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        username: 'avery',
        role: 'EMPLOYEE',
        emp_code: employee.emp_code,
        departments: [],
      } satisfies AuthUser,
      loading: false,
      login: vi.fn(),
      logout: vi.fn(),
    })

    renderOverview()

    expect(await screen.findByRole('heading', { name: /Good .* Avery Employee/i })).toBeInTheDocument()
    expect(await screen.findByText('9.00h')).toBeInTheDocument()
    expect(departmentSummary).not.toHaveBeenCalled()
    expect(departmentTrend).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('link', { name: /Attendance history/i }))
    expect(await screen.findByText('Attendance destination')).toBeInTheDocument()
  })

  test('shows authorized department metrics and supports choosing a trend department', async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        username: 'team-lead',
        role: 'MANAGER',
        emp_code: null,
        departments: ['Engineering', 'Sales'],
      } satisfies AuthUser,
      loading: false,
      login: vi.fn(),
      logout: vi.fn(),
    })

    renderOverview()

    expect(await screen.findByText('Team members')).toBeInTheDocument()
    expect(await screen.findByText('Present today')).toBeInTheDocument()
    expect(await screen.findByText('Department comparison')).toBeInTheDocument()
    await waitFor(() => expect(departmentTrend).toHaveBeenCalledWith(
      'Engineering',
      expect.any(String),
      expect.any(String),
    ))

    fireEvent.change(screen.getByLabelText('Department'), { target: { value: 'Sales' } })
    await waitFor(() => expect(departmentTrend).toHaveBeenCalledWith(
      'Sales',
      expect.any(String),
      expect.any(String),
    ))
    expect(screen.getByRole('link', { name: /View employees/i })).toBeInTheDocument()
  })

  test('uses compact empty states when the APIs return no observations', async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        username: 'hr-user',
        role: 'HR',
        emp_code: null,
        departments: [],
      } satisfies AuthUser,
      loading: false,
      login: vi.fn(),
      logout: vi.fn(),
    })
    vi.mocked(listAttendance).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
    })
    vi.mocked(departmentSummary).mockResolvedValue({ month: '2026-12', items: [] })

    renderOverview()

    expect(await screen.findByText('No attendance recorded today')).toBeInTheDocument()
    expect(screen.getByText('No department data this month')).toBeInTheDocument()
    expect(screen.getByText('No attendance activity today')).toBeInTheDocument()
  })

  test('shows an explicit attendance error instead of presenting a failed query as zero', async () => {
    vi.mocked(useAuth).mockReturnValue({
      user: {
        username: 'avery',
        role: 'EMPLOYEE',
        emp_code: employee.emp_code,
        departments: [],
      } satisfies AuthUser,
      loading: false,
      login: vi.fn(),
      logout: vi.fn(),
    })
    vi.mocked(listAttendance).mockRejectedValue(new Error('Attendance service unavailable'))

    renderOverview()

    expect(await screen.findByText('This section could not be loaded.')).toBeInTheDocument()
    expect(screen.getByText('Could not load today’s attendance')).toBeInTheDocument()
    expect(screen.queryByText('No attendance record is available')).not.toBeInTheDocument()
  })
})
