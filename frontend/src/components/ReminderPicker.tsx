// Choosing how many days before an event to send reminders.
// Used in the event form, and later for the user's default reminders in settings.

import { useState, type ReactNode } from 'react'
import { formatReminderDay } from '../format'

export const MAX_REMINDER_DAYS_BEFORE = 365
export const MAX_REMINDERS = 10

const PRESETS = [0, 1, 2, 3, 7, 14, 30]

export function ReminderPicker({
  value,
  onChange,
  label = 'מתי לשלוח תזכורת?',
}: {
  value: number[]
  onChange: (days: number[]) => void
  label?: string
}) {
  const [custom, setCustom] = useState('')
  const [customError, setCustomError] = useState('')
  const full = value.length >= MAX_REMINDERS

  function toggle(days: number) {
    if (value.includes(days)) {
      onChange(value.filter((d) => d !== days))
    } else if (!full) {
      onChange([...value, days].sort((a, b) => a - b))
    }
  }

  function addCustom() {
    setCustomError('')
    const days = Number(custom)
    if (custom.trim() === '' || !Number.isInteger(days) || days < 0 || days > MAX_REMINDER_DAYS_BEFORE) {
      setCustomError(`צריך מספר שלם בין 0 ל־${MAX_REMINDER_DAYS_BEFORE}.`)
      return
    }
    if (value.includes(days)) {
      setCustomError('התזכורת הזאת כבר נבחרה.')
      return
    }
    if (full) {
      setCustomError(`אפשר לבחור עד ${MAX_REMINDERS} תזכורות.`)
      return
    }
    onChange([...value, days].sort((a, b) => a - b))
    setCustom('')
  }

  const extra = value.filter((days) => !PRESETS.includes(days))

  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium text-slate-700">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {PRESETS.map((days) => (
          <Chip key={days} selected={value.includes(days)} disabled={full} onClick={() => toggle(days)}>
            {formatReminderDay(days)}
          </Chip>
        ))}
        {extra.map((days) => (
          <Chip key={days} selected onClick={() => toggle(days)}>
            {formatReminderDay(days)} ✕
          </Chip>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-slate-600">מספר ימים אחר:</span>
        <input
          type="number"
          inputMode="numeric"
          min={0}
          max={MAX_REMINDER_DAYS_BEFORE}
          dir="ltr"
          value={custom}
          onChange={(e) => setCustom(e.target.value)}
          onKeyDown={(e) => {
            // Enter adds the number instead of submitting the whole form
            if (e.key === 'Enter') {
              e.preventDefault()
              addCustom()
            }
          }}
          className="w-20 rounded-lg border border-slate-300 bg-white px-2 py-1 shadow-sm outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100"
        />
        <button
          type="button"
          onClick={addCustom}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700 hover:bg-slate-100"
        >
          הוספה
        </button>
      </div>
      {customError && <p className="mt-1 text-xs text-red-600">{customError}</p>}

      <p className="mt-2 text-xs text-slate-500">
        {value.length === 0
          ? 'לא נבחרו תזכורות. לא יישלח מייל על האירוע הזה.'
          : `נבחרו ${value.length === 1 ? 'תזכורת אחת' : `${value.length} תזכורות`}. אפשר עד ${MAX_REMINDERS}.`}
      </p>
    </fieldset>
  )
}

function Chip({
  selected,
  disabled = false,
  onClick,
  children,
}: {
  selected: boolean
  disabled?: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      disabled={disabled && !selected}
      onClick={onClick}
      className={`rounded-full border px-3 py-1 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
        selected
          ? 'border-rose-400 bg-rose-50 font-medium text-rose-700'
          : 'border-slate-300 bg-white text-slate-600 hover:bg-slate-50'
      }`}
    >
      {selected ? '✓ ' : ''}
      {children}
    </button>
  )
}
