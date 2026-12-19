import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import type { UserRole } from '../types'
import { LoadingBlock } from './Loading'

export function ProtectedRoute({
  roles,
  children,
}: {
  roles?: UserRole[]
  children?: React.ReactNode
}) {
  const { user, loading } = useAuth()
  if (loading) return <LoadingBlock label="Checking session..." />
  if (!user) return <Navigate to="/login" replace />
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />
  return children ? <>{children}</> : <Outlet />
}
