// Showing events, dates and reminders in Hebrew.

import type { Event, EventType } from './api'

export const EVENT_TYPE_LABELS: Record<EventType, string> = {
  birthday: 'יום הולדת',
  anniversary: 'יום נישואין',
  yahrzeit: 'יארצייט',
  other: 'אחר',
}

export const EVENT_TYPE_ICONS: Record<EventType, string> = {
  birthday: '🎂',
  anniversary: '💍',
  yahrzeit: '🕯️',
  other: '📅',
}

/** Index = month number (1 = January). */
export const GREGORIAN_MONTHS = [
  '',
  'ינואר',
  'פברואר',
  'מרץ',
  'אפריל',
  'מאי',
  'יוני',
  'יולי',
  'אוגוסט',
  'ספטמבר',
  'אוקטובר',
  'נובמבר',
  'דצמבר',
]

/** Index = month number as stored by the server (see backend/app/models.py). */
export const HEBREW_MONTHS = [
  '',
  'ניסן',
  'אייר',
  'סיוון',
  'תמוז',
  'אב',
  'אלול',
  'תשרי',
  'חשוון',
  'כסלו',
  'טבת',
  'שבט',
  'אדר',
  'אדר ב׳',
  'אדר א׳',
]

const ONES = ['', 'א', 'ב', 'ג', 'ד', 'ה', 'ו', 'ז', 'ח', 'ט']
const TENS = ['', 'י', 'כ', 'ל', 'מ', 'נ', 'ס', 'ע', 'פ', 'צ']
const HUNDREDS = ['', 'ק', 'ר', 'ש', 'ת']

/** A number from 1 to 999 in Hebrew letters, e.g. 15 → ט״ו, 750 → תש״נ. */
export function hebrewNumeral(value: number): string {
  let rest = value % 1000
  let letters = ''
  while (rest >= 400) {
    letters += 'ת'
    rest -= 400
  }
  letters += HUNDREDS[Math.floor(rest / 100)]
  rest %= 100
  if (rest === 15) {
    letters += 'טו'
  } else if (rest === 16) {
    letters += 'טז'
  } else {
    letters += TENS[Math.floor(rest / 10)] + ONES[rest % 10]
  }
  if (letters.length === 1) {
    return letters + '׳'
  }
  return letters.slice(0, -1) + '״' + letters.slice(-1)
}

/** The event's date as the user entered it, e.g. "3 במרץ 1990" or "ט״ו באדר תש״נ". */
export function formatEventDate(event: Pick<Event, 'calendar' | 'day' | 'month' | 'year'>): string {
  if (event.calendar === 'gregorian') {
    const year = event.year === null ? '' : ` ${event.year}`
    return `${event.day} ב${GREGORIAN_MONTHS[event.month]}${year}`
  }
  const year = event.year === null ? '' : ` ${hebrewNumeral(event.year)}`
  return `${hebrewNumeral(event.day)} ב${HEBREW_MONTHS[event.month]}${year}`
}

export function eventLabel(event: Pick<Event, 'event_type' | 'title'>): string {
  if (event.event_type === 'other') {
    return event.title ?? EVENT_TYPE_LABELS.other
  }
  return EVENT_TYPE_LABELS[event.event_type]
}

/** How many days before the event a reminder is sent, in words. */
export function formatReminderDay(days: number): string {
  switch (days) {
    case 0:
      return 'ביום עצמו'
    case 1:
      return 'יום לפני'
    case 2:
      return 'יומיים לפני'
    case 7:
      return 'שבוע לפני'
    case 14:
      return 'שבועיים לפני'
    default:
      return `${days} ימים לפני`
  }
}

export function formatReminderDays(days: number[]): string {
  if (days.length === 0) {
    return 'בלי תזכורות'
  }
  return days.map(formatReminderDay).join(', ')
}
