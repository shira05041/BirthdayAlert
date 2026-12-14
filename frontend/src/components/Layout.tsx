import { useState } from 'react'
import { NavLink, Navigate, Outlet } from 'react-router'
import { api, errorMessage } from '../api'
import { useAuth } from '../useAuth'

const NAV_ITEMS = [
  { to: '/', label: 'אירועים קרובים' },
  { to: '/contacts', label: 'אנשי קשר' },
  { to: '/settings', label: 'הגדרות' },
]

/** The frame of every page that needs a logged-in user. */
export function Layout() {
  const { user, logout } = useAuth()

  if (user === undefined) {
    return <div className="p-8 text-center text-slate-500">טוען...</div>
  }
  if (user === null) {
    return <Navigate to="/login" replace />
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <span className="text-lg font-bold">🎂 תזכורות לימי הולדת</span>
          <nav className="flex gap-1">
            {[...NAV_ITEMS, ...(user.is_admin ? [{ to: '/admin', label: 'ניהול' }] : [])].map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-sm font-medium ${
                    isActive ? 'bg-rose-50 text-rose-700' : 'text-slate-600 hover:bg-slate-100'
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ms-auto flex items-center gap-3 text-sm">
            <span className="text-slate-600">שלום, {user.name}</span>
            <button onClick={() => logout()} className="text-slate-500 hover:text-slate-800 hover:underline">
              יציאה
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6">
        {!user.email_verified && <VerifyEmailBanner />}
        <Outlet />
      </main>
    </div>
  )
}

/** Shown until the email is verified: no reminders are sent before that. */
function VerifyEmailBanner() {
  const [state, setState] = useState<'idle' | 'sending' | 'sent'>('idle')
  const [error, setError] = useState('')

  async function resend() {
    setState('sending')
    setError('')
    try {
      await api.resendVerification()
      setState('sent')
    } catch (err) {
      setError(errorMessage(err))
      setState('idle')
    }
  }

  return (
    <div role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
      <p>
        כתובת המייל עוד לא אומתה. עד לאימות לא יישלחו תזכורות.{' '}
        {state === 'sent' ? (
          <span className="font-medium">נשלח קישור חדש.</span>
        ) : (
          <button onClick={resend} disabled={state === 'sending'} className="font-medium underline">
            {state === 'sending' ? 'שולחים...' : 'לשלוח שוב את הקישור'}
          </button>
        )}
      </p>
      {error && <p className="mt-1 text-red-700">{error}</p>}
    </div>
  )
}
