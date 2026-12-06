// Add an event (/contacts/:contactId/events/new) or edit one (/events/:id/edit).
// A new event starts with the user's default reminder days.

import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError, api, errorMessage, type CalendarType, type Contact, type EventType } from '../api'
import { ReminderPicker } from '../components/ReminderPicker'
import { Button, Card, ErrorBox, Field } from '../components/ui'
import { useAuth } from '../useAuth'
import { EVENT_TYPE_ICONS, EVENT_TYPE_LABELS, GREGORIAN_MONTHS, HEBREW_MONTHS, hebrewNumeral } from '../format'

const EVENT_TYPES: EventType[] = ['birthday', 'anniversary', 'yahrzeit', 'other']

// Hebrew months in the order of the year, starting from Tishrei (numbers as stored by the server)
const HEBREW_MONTH_ORDER = [7, 8, 9, 10, 11, 12, 14, 13, 1, 2, 3, 4, 5, 6]
const ADAR = 12
const ADAR_II = 13
const ADAR_I = 14
const CHESHVAN = 8
const KISLEV = 9
// Hebrew months that always have 29 days: Iyar, Tammuz, Elul, Tevet, Adar, Adar II
const HEBREW_29_DAY_MONTHS = [2, 4, 6, 10, 12, 13]

const MIN_GREGORIAN_YEAR = 1900
const MIN_HEBREW_YEAR = 5660

function isHebrewLeapYear(year: number): boolean {
  return (7 * year + 1) % 19 < 7
}

function gregorianDaysInMonth(month: number, year: number | null): number {
  // Without a year, 29 February is allowed (it is checked against a leap year)
  return new Date(year ?? 2000, month, 0).getDate()
}

/** A Hebrew message if the date cannot be saved, or '' if it looks fine. */
function checkDate(calendar: CalendarType, day: number, month: number, year: number | null): string {
  const thisYear = new Date().getFullYear()
  if (calendar === 'gregorian') {
    if (year !== null && (year < MIN_GREGORIAN_YEAR || year > thisYear)) {
      return `השנה צריכה להיות בין ${MIN_GREGORIAN_YEAR} ל־${thisYear}.`
    }
    if (day > gregorianDaysInMonth(month, year)) {
      return `אין ${day} ב${GREGORIAN_MONTHS[month]}${year === null ? '' : ` ${year}`}.`
    }
    return ''
  }

  // The Hebrew year changes in the autumn, so this year is the Gregorian year + 3760 or + 3761
  const maxHebrewYear = thisYear + 3761
  if (year !== null && (year < MIN_HEBREW_YEAR || year > maxHebrewYear)) {
    return `השנה העברית צריכה להיות בין ${MIN_HEBREW_YEAR} ל־${maxHebrewYear}. למשל 5750 עבור תש״נ.`
  }
  if (day === 30 && HEBREW_29_DAY_MONTHS.includes(month)) {
    return `בחודש ${HEBREW_MONTHS[month]} יש רק 29 ימים.`
  }
  if (year !== null) {
    const leap = isHebrewLeapYear(year)
    if (month === ADAR && leap) {
      return `שנת ${hebrewNumeral(year)} מעוברת. צריך לבחור אדר א׳ או אדר ב׳.`
    }
    if ((month === ADAR_I || month === ADAR_II) && !leap) {
      return `שנת ${hebrewNumeral(year)} אינה מעוברת. צריך לבחור אדר.`
    }
  }
  return ''
}

const SELECT_CLASSES =
  'block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 shadow-sm outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100'

export function EventFormPage() {
  const params = useParams()
  const eventId = params.id === undefined ? null : Number(params.id)
  const isEdit = eventId !== null
  const navigate = useNavigate()
  const { user } = useAuth()

  const [contacts, setContacts] = useState<Contact[] | null>(null)
  const [reminderDays, setReminderDays] = useState<number[]>(() => user?.default_reminder_days ?? [])
  const [contactId, setContactId] = useState(params.contactId ?? '')
  const [eventType, setEventType] = useState<EventType>('birthday')
  const [title, setTitle] = useState('')
  const [calendar, setCalendar] = useState<CalendarType>('gregorian')
  const [calendarTouched, setCalendarTouched] = useState(false)
  const [day, setDay] = useState('')
  const [month, setMonth] = useState('')
  const [year, setYear] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([api.listContacts(), eventId === null ? null : api.getEvent(eventId)])
      .then(([contactList, event]) => {
        if (cancelled) return
        setContacts(contactList)
        if (event) {
          setContactId(String(event.contact_id))
          setEventType(event.event_type)
          setTitle(event.title ?? '')
          setCalendar(event.calendar)
          setCalendarTouched(true)
          setDay(String(event.day))
          setMonth(String(event.month))
          setYear(event.year === null ? '' : String(event.year))
          setReminderDays(event.reminder_days)
        }
        setLoaded(true)
      })
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
    }
  }, [eventId])

  function chooseEventType(type: EventType) {
    setEventType(type)
    // A yahrzeit is almost always kept by the Hebrew date
    if (type === 'yahrzeit' && !calendarTouched && calendar !== 'hebrew') {
      chooseCalendar('hebrew', false)
    }
  }

  function chooseCalendar(value: CalendarType, byUser = true) {
    if (byUser) setCalendarTouched(true)
    if (value === calendar) return
    setCalendar(value)
    // Month numbers mean different months in each calendar, so start the date over
    setMonth('')
    setYear('')
    if (Number(day) > 30) setDay('')
  }

  async function handleSubmit(formEvent: FormEvent) {
    formEvent.preventDefault()
    setError('')

    if (!contactId) return setError('צריך לבחור איש קשר.')
    if (eventType === 'other' && !title.trim()) return setError('לאירוע מסוג "אחר" צריך לכתוב שם.')
    if (!day || !month) return setError('צריך לבחור יום וחודש.')
    const yearValue = year.trim() === '' ? null : Number(year)
    if (yearValue !== null && !Number.isInteger(yearValue)) return setError('השנה צריכה להיות מספר.')
    const dateProblem = checkDate(calendar, Number(day), Number(month), yearValue)
    if (dateProblem) return setError(dateProblem)

    const data = {
      contact_id: Number(contactId),
      event_type: eventType,
      title: eventType === 'other' ? title.trim() : null,
      calendar,
      day: Number(day),
      month: Number(month),
      year: yearValue,
      reminder_days: reminderDays,
    }
    setBusy(true)
    try {
      if (eventId === null) {
        await api.createEvent(data)
      } else {
        await api.updateEvent(eventId, data)
      }
      navigate('/contacts')
    } catch (err) {
      const missingThirtieth =
        err instanceof ApiError && err.status === 422 && data.day === 30 && [CHESHVAN, KISLEV].includes(data.month)
      setError(
        missingThirtieth
          ? `בשנה שנבחרה אין ל׳ ב${HEBREW_MONTHS[data.month]}. אפשר להשאיר את השנה ריקה, או לבדוק את התאריך.`
          : errorMessage(err),
      )
      setBusy(false)
    }
  }

  async function handleDelete() {
    if (eventId === null || !window.confirm('למחוק את האירוע?')) return
    setBusy(true)
    try {
      await api.deleteEvent(eventId)
      navigate('/contacts')
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  const dayCount = calendar === 'hebrew' ? 30 : 31
  const monthOptions =
    calendar === 'hebrew'
      ? HEBREW_MONTH_ORDER.map((value) => ({ value, label: HEBREW_MONTHS[value] }))
      : GREGORIAN_MONTHS.slice(1).map((label, index) => ({ value: index + 1, label }))
  const yearNumber = Number(year)
  const hebrewYearPreview =
    calendar === 'hebrew' && Number.isInteger(yearNumber) && yearNumber >= MIN_HEBREW_YEAR
      ? hebrewNumeral(yearNumber)
      : ''

  return (
    <div className="mx-auto max-w-lg space-y-4">
      <h1 className="text-2xl font-bold">{isEdit ? 'עריכת אירוע' : 'אירוע חדש'}</h1>
      <Card>
        {!loaded ? (
          error ? <ErrorBox>{error}</ErrorBox> : <p className="text-slate-500">טוען...</p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-5">
            <label className="block">
              <span className="mb-1 block text-sm font-medium text-slate-700">איש קשר</span>
              <select
                required
                value={contactId}
                onChange={(e) => setContactId(e.target.value)}
                className={SELECT_CLASSES}
              >
                <option value="">בחירה...</option>
                {contacts?.map((contact) => (
                  <option key={contact.id} value={contact.id}>
                    {contact.name}
                  </option>
                ))}
              </select>
            </label>

            <fieldset>
              <legend className="mb-1 text-sm font-medium text-slate-700">סוג האירוע</legend>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {EVENT_TYPES.map((type) => (
                  <ChoiceButton key={type} selected={eventType === type} onClick={() => chooseEventType(type)}>
                    <span aria-hidden>{EVENT_TYPE_ICONS[type]}</span> {EVENT_TYPE_LABELS[type]}
                  </ChoiceButton>
                ))}
              </div>
            </fieldset>

            {eventType === 'other' && (
              <Field
                label="שם האירוע"
                required
                maxLength={100}
                placeholder="למשל: יום העלייה לארץ"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            )}

            <fieldset>
              <legend className="mb-1 text-sm font-medium text-slate-700">לפי איזה לוח לחשב?</legend>
              <div className="grid grid-cols-2 gap-2">
                <ChoiceButton selected={calendar === 'hebrew'} onClick={() => chooseCalendar('hebrew')}>
                  לוח עברי
                </ChoiceButton>
                <ChoiceButton selected={calendar === 'gregorian'} onClick={() => chooseCalendar('gregorian')}>
                  לוח לועזי
                </ChoiceButton>
              </div>
            </fieldset>

            <div className="grid grid-cols-[1fr_2fr] gap-3">
              <label className="block">
                <span className="mb-1 block text-sm font-medium text-slate-700">יום</span>
                <select required value={day} onChange={(e) => setDay(e.target.value)} className={SELECT_CLASSES}>
                  <option value="">-</option>
                  {Array.from({ length: dayCount }, (_, index) => index + 1).map((value) => (
                    <option key={value} value={value}>
                      {calendar === 'hebrew' ? hebrewNumeral(value) : value}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-medium text-slate-700">חודש</span>
                <select required value={month} onChange={(e) => setMonth(e.target.value)} className={SELECT_CLASSES}>
                  <option value="">בחירה...</option>
                  {monthOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {calendar === 'hebrew' && [ADAR, ADAR_I, ADAR_II].includes(Number(month)) && (
              <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                אדר: לתאריך משנה רגילה. בשנה מעוברת יצוין באדר ב׳.
                <br />
                אדר א׳ או אדר ב׳: לתאריך משנה מעוברת. בשנה רגילה יצוין באדר.
              </p>
            )}

            <div>
              <Field
                label="שנה"
                type="number"
                inputMode="numeric"
                dir="ltr"
                placeholder={calendar === 'hebrew' ? '5750' : '1990'}
                hint={
                  calendar === 'hebrew'
                    ? 'לא חובה. במספרים, למשל 5750 עבור תש״נ. בלי שנה לא יוצג גיל.'
                    : 'לא חובה. בלי שנה לא יוצג גיל.'
                }
                value={year}
                onChange={(e) => setYear(e.target.value)}
              />
              {hebrewYearPreview && <p className="mt-1 text-sm text-slate-600">שנת {hebrewYearPreview}</p>}
            </div>

            <div className="border-t border-slate-100 pt-4">
              <ReminderPicker value={reminderDays} onChange={setReminderDays} />
              {!isEdit && (
                <p className="mt-1 text-xs text-slate-500">התזכורות שנבחרו מראש הן ברירת המחדל שלך.</p>
              )}
            </div>

            <ErrorBox>{error}</ErrorBox>

            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={busy}>
                {busy ? 'שומרים...' : 'שמירה'}
              </Button>
              <Link
                to="/contacts"
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-slate-100"
              >
                ביטול
              </Link>
              {isEdit && (
                <Button type="button" variant="secondary" disabled={busy} onClick={handleDelete} className="ms-auto text-red-600">
                  מחיקת האירוע
                </Button>
              )}
            </div>
          </form>
        )}
      </Card>
    </div>
  )
}

function ChoiceButton({
  selected,
  onClick,
  children,
}: {
  selected: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onClick}
      className={`rounded-lg border px-3 py-2 text-sm font-medium transition-colors ${
        selected
          ? 'border-rose-400 bg-rose-50 text-rose-700'
          : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
      }`}
    >
      {children}
    </button>
  )
}
