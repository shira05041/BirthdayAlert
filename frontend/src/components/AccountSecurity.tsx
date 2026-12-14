// The security part of the settings page: change the password, log out everywhere, delete the account.

import { useState, type FormEvent } from 'react'
import { ApiError, api, errorMessage } from '../api'
import { useAuth } from '../useAuth'
import { Button, Card, ErrorBox, Field } from './ui'

const MIN_PASSWORD_LENGTH = 8

function wrongPasswordMessage(err: unknown): string {
  return err instanceof ApiError && err.status === 400 ? 'הסיסמה הנוכחית שגויה.' : errorMessage(err)
}

function ChangePassword() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setSaved(false)
    if (next.length < MIN_PASSWORD_LENGTH) {
      setError(`הסיסמה החדשה צריכה להיות באורך ${MIN_PASSWORD_LENGTH} תווים לפחות.`)
      return
    }
    if (next !== confirm) {
      setError('הסיסמאות החדשות אינן זהות.')
      return
    }
    setBusy(true)
    try {
      await api.changePassword(current, next)
      setCurrent('')
      setNext('')
      setConfirm('')
      setSaved(true)
    } catch (err) {
      setError(wrongPasswordMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <h3 className="font-semibold">שינוי סיסמה</h3>
      <Field
        label="סיסמה נוכחית"
        type="password"
        dir="ltr"
        autoComplete="current-password"
        required
        value={current}
        onChange={(e) => setCurrent(e.target.value)}
      />
      <Field
        label="סיסמה חדשה"
        type="password"
        dir="ltr"
        autoComplete="new-password"
        required
        maxLength={128}
        hint={`${MIN_PASSWORD_LENGTH} תווים לפחות`}
        value={next}
        onChange={(e) => setNext(e.target.value)}
      />
      <Field
        label="שוב את הסיסמה החדשה"
        type="password"
        dir="ltr"
        autoComplete="new-password"
        required
        maxLength={128}
        value={confirm}
        onChange={(e) => setConfirm(e.target.value)}
      />
      <ErrorBox>{error}</ErrorBox>
      {saved && (
        <div role="status" className="rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-700">
          הסיסמה שונתה. שאר המכשירים נותקו.
        </div>
      )}
      <Button type="submit" disabled={busy}>
        {busy ? 'שומרים...' : 'שינוי סיסמה'}
      </Button>
    </form>
  )
}

function LogoutEverywhere() {
  const { logoutAll } = useAuth()
  const [error, setError] = useState('')

  async function handleClick() {
    if (!window.confirm('להתנתק מכל המכשירים? צריך יהיה להתחבר מחדש גם כאן.')) {
      return
    }
    setError('')
    try {
      await logoutAll()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <div className="space-y-3">
      <h3 className="font-semibold">התנתקות מכל המכשירים</h3>
      <p className="text-sm text-slate-600">
        התחברת ממחשב או טלפון שאינם שלך? אפשר לנתק את כל ההתחברויות בבת אחת.
      </p>
      <ErrorBox>{error}</ErrorBox>
      <Button type="button" variant="secondary" onClick={handleClick}>
        התנתקות מכל המכשירים
      </Button>
    </div>
  )
}

function DeleteAccount() {
  const { setUser } = useAuth()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!window.confirm('למחוק את החשבון? כל אנשי הקשר והאירועים יימחקו, ואין דרך לשחזר אותם.')) {
      return
    }
    setError('')
    setBusy(true)
    try {
      await api.deleteMe(password)
      setUser(null)
    } catch (err) {
      setError(wrongPasswordMessage(err))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <h3 className="font-semibold text-red-700">מחיקת החשבון</h3>
      <p className="text-sm text-slate-600">החשבון, אנשי הקשר והאירועים יימחקו לצמיתות.</p>
      <Field
        label="סיסמה, לאישור"
        type="password"
        dir="ltr"
        autoComplete="current-password"
        required
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <ErrorBox>{error}</ErrorBox>
      <Button type="submit" variant="danger" disabled={busy}>
        {busy ? 'מוחקים...' : 'מחיקת החשבון'}
      </Button>
    </form>
  )
}

export function AccountSecurity() {
  return (
    <Card>
      <div className="space-y-6">
        <h2 className="text-lg font-semibold">אבטחה</h2>
        <ChangePassword />
        <div className="border-t border-slate-100 pt-5">
          <LogoutEverywhere />
        </div>
        <div className="border-t border-slate-100 pt-5">
          <DeleteAccount />
        </div>
      </div>
    </Card>
  )
}
