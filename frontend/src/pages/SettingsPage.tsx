// The logged-in user's settings: name, when to send emails, and default reminders for new events.

import { useState, type FormEvent } from 'react'
import { api, errorMessage } from '../api'
import { ReminderPicker } from '../components/ReminderPicker'
import { Button, Card, ErrorBox, Field } from '../components/ui'
import { useAuth } from '../useAuth'

const TIMEZONES: { value: string; label: string }[] = [
  { value: 'Asia/Jerusalem', label: 'ישראל' },
  { value: 'Europe/London', label: 'לונדון' },
  { value: 'Europe/Paris', label: 'פריז' },
  { value: 'America/New_York', label: 'ניו יורק' },
  { value: 'America/Chicago', label: 'שיקגו' },
  { value: 'America/Los_Angeles', label: 'לוס אנג׳לס' },
  { value: 'Australia/Sydney', label: 'סידני' },
  { value: 'UTC', label: 'UTC' },
]

const SELECT_CLASSES =
  'block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 shadow-sm outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100'

function hourLabel(hour: number): string {
  return `${String(hour).padStart(2, '0')}:00`
}

export function SettingsPage() {
  const { user, setUser, logoutAll } = useAuth()
  // Layout only renders this page for a logged-in user
  const current = user!

  const [name, setName] = useState(current.name)
  const [sendHour, setSendHour] = useState(current.send_hour)
  const [timezone, setTimezone] = useState(current.timezone)
  const [reminderDays, setReminderDays] = useState(current.default_reminder_days)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [securityError, setSecurityError] = useState('')

  const timezones = TIMEZONES.some((zone) => zone.value === current.timezone)
    ? TIMEZONES
    : [...TIMEZONES, { value: current.timezone, label: current.timezone }]

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setSaved(false)
    if (!name.trim()) {
      setError('צריך למלא שם.')
      return
    }
    setBusy(true)
    try {
      const updated = await api.updateMe({
        name: name.trim(),
        send_hour: sendHour,
        timezone,
        default_reminder_days: reminderDays,
      })
      setUser(updated)
      setSaved(true)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function handleLogoutAll() {
    if (!window.confirm('להתנתק מכל המכשירים? צריך יהיה להתחבר מחדש גם כאן.')) {
      return
    }
    setSecurityError('')
    try {
      await logoutAll()
    } catch (err) {
      setSecurityError(errorMessage(err))
    }
  }

  // Any change hides the "saved" message
  function changed<T>(setter: (value: T) => void) {
    return (value: T) => {
      setSaved(false)
      setter(value)
    }
  }

  return (
    <div className="mx-auto max-w-lg space-y-4">
      <h1 className="text-2xl font-bold">הגדרות</h1>
      <Card>
        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <span className="mb-1 block text-sm font-medium text-slate-700">מייל</span>
            <p dir="ltr" className="text-end text-slate-600">
              {current.email}
            </p>
            <span className="mt-1 block text-xs text-slate-500">לכתובת הזאת נשלחות התזכורות.</span>
          </div>

          <Field
            label="שם"
            required
            maxLength={100}
            value={name}
            onChange={(e) => changed(setName)(e.target.value)}
          />

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="mb-1 block text-sm font-medium text-slate-700">שעת שליחה</span>
              <select
                value={sendHour}
                onChange={(e) => changed(setSendHour)(Number(e.target.value))}
                className={SELECT_CLASSES}
              >
                {Array.from({ length: 24 }, (_, hour) => (
                  <option key={hour} value={hour}>
                    {hourLabel(hour)}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-medium text-slate-700">אזור זמן</span>
              <select
                value={timezone}
                onChange={(e) => changed(setTimezone)(e.target.value)}
                className={SELECT_CLASSES}
              >
                {timezones.map((zone) => (
                  <option key={zone.value} value={zone.value}>
                    {zone.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="border-t border-slate-100 pt-4">
            <ReminderPicker
              label="תזכורות ברירת מחדל"
              value={reminderDays}
              onChange={changed(setReminderDays)}
            />
            <p className="mt-1 text-xs text-slate-500">
              אירוע חדש יקבל את התזכורות האלה. אירועים קיימים לא ישתנו.
            </p>
          </div>

          <ErrorBox>{error}</ErrorBox>
          {saved && (
            <div role="status" className="rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-700">
              ההגדרות נשמרו.
            </div>
          )}

          <Button type="submit" disabled={busy}>
            {busy ? 'שומרים...' : 'שמירה'}
          </Button>
        </form>
      </Card>

      <Card>
        <div className="space-y-3">
          <h2 className="text-lg font-semibold">אבטחה</h2>
          <p className="text-sm text-slate-600">
            התחברת ממחשב או טלפון שאינם שלך? אפשר לנתק את כל ההתחברויות בבת אחת.
          </p>
          <ErrorBox>{securityError}</ErrorBox>
          <Button type="button" variant="secondary" onClick={handleLogoutAll}>
            התנתקות מכל המכשירים
          </Button>
        </div>
      </Card>
    </div>
  )
}
