import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { test, expect, vi } from 'vitest'
import LoginPage from './LoginPage'

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    login: vi.fn(),
  }),
}))

test('shows login validation errors for empty fields', async () => {
  const user = userEvent.setup()
  render(
    <MemoryRouter>
      <LoginPage />
    </MemoryRouter>,
  )
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByText('Username is required')).toBeInTheDocument()
  expect(await screen.findByText('Password must be at least 8 characters')).toBeInTheDocument()
})
