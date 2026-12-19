import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Eye, EyeOff, LockKeyhole, ScanLine, UserRound } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { useAuth } from '../context/AuthContext'
import { apiErrorMessage } from '../api/client'

const schema = z.object({
  username: z.string().min(1, 'Username is required'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
})

type FormValues = z.infer<typeof schema>

export default function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) })

  const submit = async (values: FormValues) => {
    setError('')
    try {
      await login(values.username, values.password)
      navigate('/', { replace: true })
    } catch (caught) {
      setError(apiErrorMessage(caught))
    }
  }

  return (
    <main className="grid min-h-screen bg-white lg:grid-cols-[1.08fr_0.92fr]">
      <section className="relative hidden min-h-screen items-center overflow-hidden bg-slate-950 p-12 lg:flex xl:p-16">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className="absolute -right-36 -top-32 h-[34rem] w-[34rem] rounded-full border border-blue-400/15" />
          <div className="absolute -right-16 top-[-7rem] h-[28rem] w-[28rem] rounded-full border border-blue-400/10" />
          <div className="absolute -bottom-48 -left-32 h-[30rem] w-[30rem] rounded-full border border-white/5" />
          <div className="absolute inset-0 bg-[radial-gradient(circle_at_78%_30%,rgba(37,99,235,0.2),transparent_35%)]" />
        </div>
        <div className="relative z-10 max-w-xl text-white">
          <div className="mb-12 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 shadow-lg shadow-blue-950/30">
              <ScanLine className="h-5 w-5" />
            </div>
            <div>
              <p className="text-base font-bold tracking-wide">HROne</p>
              <p className="text-xs font-medium text-slate-400">Attendance Suite</p>
            </div>
          </div>
          <p className="mb-3 text-xs font-semibold uppercase tracking-[0.2em] text-blue-300">Workforce operations</p>
          <h1 className="max-w-lg text-4xl font-bold leading-tight tracking-tight xl:text-5xl">
            Your people, <span className="text-blue-300">in sync.</span>
          </h1>
          <p className="mt-5 max-w-lg text-base leading-7 text-slate-300 xl:text-lg">
            Attendance, department insights and workforce operations in one secure workspace.
          </p>
          <div className="mt-10 flex items-center gap-3 text-sm text-slate-400">
            <span className="h-px w-8 bg-blue-500" />
            Built for clear, accountable attendance workflows
          </div>
        </div>
      </section>
      <section className="flex min-h-screen items-center justify-center px-5 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <div className="mb-8">
            <div className="mb-7 flex items-center gap-2.5 lg:hidden">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white">
                <ScanLine className="h-5 w-5" />
              </span>
              <span>
                <span className="block text-sm font-bold text-slate-950">HROne</span>
                <span className="block text-xs font-medium text-slate-500">Attendance Suite</span>
              </span>
            </div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-blue-700">Secure workspace</p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-950">Welcome back</h2>
            <p className="mt-2 text-sm text-slate-500">Sign in to continue to your workspace.</p>
          </div>
          {error && (
            <div role="alert" className="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {error}
            </div>
          )}
          <form onSubmit={handleSubmit(submit)} className="space-y-5">
            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-slate-700">Username</span>
              <div className="relative">
                <UserRound className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  {...register('username')}
                  autoComplete="username"
                  className="h-12 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-4 text-sm outline-none transition focus:border-blue-500 focus:ring-4 focus:ring-blue-100"
                  placeholder="Your username"
                />
              </div>
              {errors.username && <p className="mt-1 text-xs text-red-600">{errors.username.message}</p>}
            </label>
            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-slate-700">Password</span>
              <div className="relative">
                <LockKeyhole className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  {...register('password')}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  className="h-12 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-12 text-sm outline-none transition focus:border-blue-500 focus:ring-4 focus:ring-blue-100"
                  placeholder="Your password"
                />
                <button
                  type="button"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                  onClick={() => setShowPassword((value) => !value)}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>}
            </label>
            <button
              type="submit"
              disabled={isSubmitting}
              className="h-12 w-full rounded-xl bg-blue-600 text-sm font-semibold text-white shadow-sm shadow-blue-900/10 transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
            </button>
          </form>
        </div>
      </section>
    </main>
  )
}
