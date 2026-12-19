import { useAuth } from '../context/AuthContext'

export default function ProfilePage() {
  const { user, logout } = useAuth()
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-slate-950 text-xl font-bold text-white">
            {user?.username.slice(0, 1).toUpperCase()}
          </div>
          <div>
            <h2 className="text-xl font-bold text-slate-950">{user?.username}</h2>
            <p className="mt-1 text-sm font-semibold text-blue-600">{user?.role}</p>
          </div>
        </div>
        <dl className="mt-6 grid gap-4 sm:grid-cols-2">
          <div className="rounded-xl bg-slate-50 p-4">
            <dt className="text-xs text-slate-400">Employee code</dt>
            <dd className="mt-1 font-semibold">{user?.emp_code || 'Not linked'}</dd>
          </div>
          <div className="rounded-xl bg-slate-50 p-4">
            <dt className="text-xs text-slate-400">Departments</dt>
            <dd className="mt-1 font-semibold">{user?.departments.length ? user.departments.join(', ') : 'Organization-wide'}</dd>
          </div>
        </dl>
        <button type="button" onClick={logout} className="mt-6 h-10 rounded-xl border border-red-200 px-4 text-sm font-semibold text-red-600 hover:bg-red-50">
          Logout
        </button>
      </section>
    </div>
  )
}
