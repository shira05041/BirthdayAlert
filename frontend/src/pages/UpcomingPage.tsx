// The home page: events in the coming days, nearest first.

import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api, errorMessage, type UpcomingEvent } from '../api'
import { Card, ErrorBox } from '../components/ui'
import {
  EVENT_TYPE_ICONS,
  eventLabel,
  formatDaysUntil,
  formatGregorianLong,
  formatHebrewDate,
  formatYears,
  parseIsoDate,
} from '../format'

const RANGES = [
  { days: 7, label: 'שבוע' },
  { days: 30, label: 'חודש' },
  { days: 90, label: '3 חודשים' },
  { days: 365, label: 'שנה' },
]

const GROUPS = [
  { title: 'היום', test: (days: number) => days === 0 },
  { title: 'בשבוע הקרוב', test: (days: number) => days >= 1 && days <= 7 },
  { title: 'בהמשך', test: (days: number) => days > 7 },
]

export function UpcomingPage() {
  const [range, setRange] = useState(30)
  const [items, setItems] = useState<UpcomingEvent[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api
      .upcomingEvents(range)
      .then((data) => !cancelled && setItems(data))
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
    }
  }, [range])

  function chooseRange(days: number) {
    if (days === range) return
    setItems(null)
    setError('')
    setRange(days)
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">אירועים קרובים</h1>
        <div className="flex rounded-lg border border-slate-300 bg-white p-0.5 text-sm" role="group" aria-label="טווח זמן">
          {RANGES.map((option) => (
            <button
              key={option.days}
              type="button"
              aria-pressed={range === option.days}
              onClick={() => chooseRange(option.days)}
              className={`rounded-md px-3 py-1 font-medium ${
                range === option.days ? 'bg-rose-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <ErrorBox>{error}</ErrorBox>

      {items === null && !error && <p className="text-slate-500">טוען...</p>}

      {items?.length === 0 && (
        <Card className="text-center text-slate-600">
          <div className="text-4xl" aria-hidden>
            🗓️
          </div>
          <p className="mt-2">אין אירועים בטווח הזה.</p>
          <p className="mt-1 text-sm text-slate-500">
            אפשר לבחור טווח ארוך יותר, או{' '}
            <Link to="/contacts" className="font-medium text-rose-600 hover:underline">
              להוסיף אירועים לאנשי הקשר
            </Link>
            .
          </p>
        </Card>
      )}

      {items &&
        items.length > 0 &&
        GROUPS.map((group) => {
          const groupItems = items.filter((item) => group.test(item.days_until))
          if (groupItems.length === 0) return null
          return (
            <section key={group.title} className="space-y-2">
              <h2 className="text-sm font-semibold text-slate-500">{group.title}</h2>
              <ul className="space-y-2">
                {groupItems.map((item) => (
                  <li key={item.event.id}>
                    <UpcomingCard item={item} />
                  </li>
                ))}
              </ul>
            </section>
          )
        })}
    </div>
  )
}

function UpcomingCard({ item }: { item: UpcomingEvent }) {
  const { event } = item
  const date = parseIsoDate(item.occurrence_date)
  const years = formatYears(event.event_type, item.years)
  const today = item.days_until === 0

  return (
    <Link
      to={`/events/${event.id}/edit`}
      className={`flex items-center gap-4 rounded-2xl border bg-white p-4 shadow-sm transition-colors hover:bg-slate-50 ${
        today ? 'border-rose-300 ring-1 ring-rose-200' : 'border-slate-200'
      }`}
    >
      <div className="text-3xl" aria-hidden>
        {EVENT_TYPE_ICONS[event.event_type]}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className="font-semibold">{item.contact_name}</span>
          <span className="text-slate-600">{eventLabel(event)}</span>
          {years && <span className="text-sm text-slate-500">· {years}</span>}
        </div>
        <div className="mt-0.5 text-sm text-slate-500">
          {event.calendar === 'hebrew' ? (
            <>
              <span className="text-slate-700">{formatHebrewDate(date)}</span> · {formatGregorianLong(date)}
            </>
          ) : (
            <>
              <span className="text-slate-700">{formatGregorianLong(date)}</span> · {formatHebrewDate(date)}
            </>
          )}
        </div>
      </div>
      <div
        className={`shrink-0 rounded-full px-3 py-1 text-sm font-medium ${
          today ? 'bg-rose-600 text-white' : item.days_until <= 7 ? 'bg-rose-50 text-rose-700' : 'bg-slate-100 text-slate-600'
        }`}
      >
        {formatDaysUntil(item.days_until)}
      </div>
    </Link>
  )
}
