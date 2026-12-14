import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { ApiError, api, errorMessage } from '../api'
import { useAuth } from '../useAuth'
import { Button, Card, ErrorBox, Field } from '../components/ui'

const MIN_PASSWORD_LENGTH = 8

export function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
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
  const [sentTo, setSentTo] = useState('')

  if (user) {
    return <Navigate to="/" replace />
  }

  if (sentTo) {
    return (
      <AuthLayout title="כמעט סיימנו">
        <div className="space-y-3 text-slate-700">
          <p>שלחנו קישור לאימות לכתובת:</p>
          <p dir="ltr" className="text-end font-medium">
            {sentTo}
          </p>
          <p>יש ללחוץ על הקישור במייל כדי להיכנס. כדאי לבדוק גם בתיקיית הספאם.</p>
        </div>
      </AuthLayout>
    )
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
      setSentTo(email.trim())
    } catch (err) {
      setError(errorMessage(err))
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

/** Opened from the link in the verification email: confirms the email and logs in. */
export function VerifyEmailPage() {
  const { setUser } = useAuth()
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [status, setStatus] = useState<'working' | 'done' | 'failed'>(token ? 'working' : 'failed')
  const [error, setError] = useState(token ? '' : 'הקישור חסר או שגוי.')
  // A token works once; React may run the effect twice in development
  const started = useRef(false)

  useEffect(() => {
    if (!token || started.current) {
      return
    }
    started.current = true
    api
      .verifyEmail(token)
      .then((verified) => {
        setUser(verified)
        setStatus('done')
      })
      .catch((err) => {
        setStatus('failed')
        setError(
          err instanceof ApiError && err.status === 400
            ? 'הקישור כבר נוצל או שפג תוקפו. אפשר להתחבר ולבקש קישור חדש.'
            : errorMessage(err),
        )
      })
  }, [token, setUser])

  if (status === 'done') {
    return <Navigate to="/" replace />
  }

  return (
    <AuthLayout title="אימות המייל">
      {status === 'working' ? (
        <p className="text-slate-600">מאמתים...</p>
      ) : (
        <div className="space-y-4">
          <ErrorBox>{error}</ErrorBox>
          <Link to="/login" className="block text-center font-medium text-rose-600 hover:underline">
            להתחברות
          </Link>
        </div>
      )}
    </AuthLayout>
  )
}
