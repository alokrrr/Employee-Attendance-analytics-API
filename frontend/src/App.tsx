import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { lazy, Suspense } from 'react'
import { AuthProvider } from './context/AuthContext'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AppLayout } from './layout/AppLayout'
import { LoadingBlock } from './components/Loading'

const LoginPage = lazy(() => import('./pages/LoginPage'))
const OverviewPage = lazy(() => import('./pages/OverviewPage'))
const AttendancePage = lazy(() => import('./pages/AttendancePage'))
const EmployeesPage = lazy(() => import('./pages/EmployeesPage'))
const RegularizationPage = lazy(() => import('./pages/RegularizationPage'))
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage'))
const AnomalyPage = lazy(() => import('./pages/AnomalyPage'))
const ForecastingPage = lazy(() => import('./pages/ForecastingPage'))
const ProfilePage = lazy(() => import('./pages/ProfilePage'))

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Suspense fallback={<LoadingBlock label="Loading application..." />}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route index element={<OverviewPage />} />
              <Route path="attendance" element={<AttendancePage />} />
              <Route
                path="employees"
                element={
                  <ProtectedRoute roles={['MANAGER', 'HR', 'ADMIN']}>
                    <EmployeesPage />
                  </ProtectedRoute>
                }
              />
              <Route path="regularization" element={<RegularizationPage />} />
              <Route
                path="analytics"
                element={
                  <ProtectedRoute roles={['MANAGER', 'HR', 'ADMIN']}>
                    <AnalyticsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="anomalies"
                element={
                  <ProtectedRoute roles={['MANAGER', 'HR', 'ADMIN']}>
                    <AnomalyPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="forecasting"
                element={
                  <ProtectedRoute roles={['MANAGER', 'HR', 'ADMIN']}>
                    <ForecastingPage />
                  </ProtectedRoute>
                }
              />
              <Route path="profile" element={<ProfilePage />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </AuthProvider>
    </BrowserRouter>
  )
}
