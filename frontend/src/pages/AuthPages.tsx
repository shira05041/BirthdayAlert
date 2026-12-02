import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate } from 'react-router'
import { ApiError, errorMessage } from '../api'
import { useAuth } from '../useAuth'
import { Button, Card, ErrorBox, Field } from '../components/ui'

const MIN_PASSWORD_LENGTH = 8

function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="text-5xl" aria-hidden>
            🎂
          </div>
          <h1 className="mt-2 text-2xl font-bold">תזכורות לימי הולדת</h1>
        </div>
        <Card>
          <h2 className="mb-4 text-lg font-semibold">{title}</h2>
          {children}
        </Card>
      </div>
    </div>
  )
}

export function LoginPage() {
  const { user, login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) {
    return <Navigate to="/" replace />
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await login(email, password)
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? 'המייל או הסיסמה שגויים.' : errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="התחברות">
      <form onSubmit={handleSubmit} className="space-y-4">
        <Field
          label="מייל"
          type="email"
          dir="ltr"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          label="סיסמה"
          type="password"
          dir="ltr"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <ErrorBox>{error}</ErrorBox>
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? 'מתחברים...' : 'כניסה'}
        </Button>
      </form>
      <p className="mt-4 text-center text-sm text-slate-600">
        עוד אין לך חשבון?{' '}
        <Link to="/register" className="font-medium text-rose-600 hover:underline">
          להרשמה
        </Link>
      </p>
    </AuthLayout>
  )
}

export function RegisterPage() {
  const { user, register } = useAuth()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) {
    return <Navigate to="/" replace />
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (password.length < MIN_PASSWORD_LENGTH) {
      setError(`הסיסמה צריכה להיות באורך ${MIN_PASSWORD_LENGTH} תווים לפחות.`)
      return
    }
    setBusy(true)
    try {
      await register(email, password, name)
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? 'המייל הזה כבר רשום. אפשר להתחבר.' : errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="הרשמה">
      <form onSubmit={handleSubmit} className="space-y-4">
        <Field
          label="שם"
          autoComplete="name"
          required
          maxLength={100}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Field
          label="מייל"
          type="email"
          dir="ltr"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          label="סיסמה"
          type="password"
          dir="ltr"
          autoComplete="new-password"
          required
          maxLength={128}
          hint={`${MIN_PASSWORD_LENGTH} תווים לפחות`}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <ErrorBox>{error}</ErrorBox>
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? 'נרשמים...' : 'הרשמה'}
        </Button>
      </form>
      <p className="mt-4 text-center text-sm text-slate-600">
        כבר יש לך חשבון?{' '}
        <Link to="/login" className="font-medium text-rose-600 hover:underline">
          להתחברות
        </Link>
      </p>
    </AuthLayout>
  )
}
