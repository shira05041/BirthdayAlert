// Talking to the server. All requests go to /api, which the dev server forwards to FastAPI.
// The login token lives in an httponly cookie, so there is nothing to store here.

const API_BASE = import.meta.env.VITE_API_URL ?? '/api'

// ---------------------------------------------------------------- types (match backend/app/schemas.py)

export type EventType = 'birthday' | 'anniversary' | 'yahrzeit' | 'other'
export type CalendarType = 'gregorian' | 'hebrew'

export interface User {
  id: number
  email: string
  name: string
  /** Reminders are sent only after the email is verified */
  email_verified: boolean
  send_hour: number
  timezone: string
  default_reminder_days: number[]
}

export interface Event {
  id: number
  contact_id: number
  event_type: EventType
  title: string | null
  calendar: CalendarType
  day: number
  month: number
  year: number | null
  reminder_days: number[]
}

export interface Contact {
  id: number
  name: string
  relation: string | null
  email: string | null
  notes: string | null
  events: Event[]
}

export interface UpcomingEvent {
  event: Event
  contact_name: string
  occurrence_date: string // YYYY-MM-DD, Gregorian
  days_until: number
  years: number | null
}

// ---------------------------------------------------------------- errors

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`)
    this.status = status
    this.detail = detail
  }
}

/** A Hebrew message for an error, for showing to the user. */
export function errorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return 'אין חיבור לשרת. כדאי לנסות שוב בעוד רגע.'
  }
  switch (error.status) {
    case 401:
      return 'צריך להתחבר מחדש.'
    case 403:
      return 'החשבון חסום. אפשר לפנות למנהל המערכת.'
    case 404:
      return 'הפריט לא נמצא. אולי הוא נמחק.'
    case 422:
      return 'חלק מהפרטים לא תקינים. כדאי לבדוק את הטופס.'
    case 429:
      return 'יותר מדי ניסיונות. אפשר לנסות שוב בעוד כמה דקות.'
    default:
      return 'משהו השתבש בשרת. כדאי לנסות שוב.'
  }
}

// ---------------------------------------------------------------- requests

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(API_BASE + path, {
    method,
    credentials: 'include',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (response.status === 204) {
    return undefined as T
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(response.status, data?.detail ?? null)
  }
  return data as T
}

export const api = {
  register: (data: { email: string; password: string; name: string }) =>
    request<{ detail: string }>('POST', '/auth/register', data),
  verifyEmail: (token: string) => request<User>('POST', '/auth/verify-email', { token }),
  resendVerification: () => request<void>('POST', '/auth/resend-verification'),
  forgotPassword: (email: string) => request<{ detail: string }>('POST', '/auth/forgot-password', { email }),
  resetPassword: (token: string, password: string) =>
    request<User>('POST', '/auth/reset-password', { token, password }),
  login: (data: { email: string; password: string }) => request<User>('POST', '/auth/login', data),
  logout: () => request<void>('POST', '/auth/logout'),
  logoutAll: () => request<void>('POST', '/auth/logout-all'),

  me: () => request<User>('GET', '/users/me'),
  updateMe: (data: Partial<Omit<User, 'id' | 'email' | 'email_verified'>>) =>
    request<User>('PATCH', '/users/me', data),
  changePassword: (current_password: string, new_password: string) =>
    request<void>('POST', '/users/me/password', { current_password, new_password }),
  deleteMe: (password: string) => request<void>('DELETE', '/users/me', { password }),

  listContacts: () => request<Contact[]>('GET', '/contacts'),
  getContact: (id: number) => request<Contact>('GET', `/contacts/${id}`),
  createContact: (data: ContactInput) => request<Contact>('POST', '/contacts', data),
  updateContact: (id: number, data: Partial<ContactInput>) =>
    request<Contact>('PATCH', `/contacts/${id}`, data),
  deleteContact: (id: number) => request<void>('DELETE', `/contacts/${id}`),

  getEvent: (id: number) => request<Event>('GET', `/events/${id}`),
  createEvent: (data: EventInput) => request<Event>('POST', '/events', data),
  updateEvent: (id: number, data: Partial<EventInput>) => request<Event>('PATCH', `/events/${id}`, data),
  deleteEvent: (id: number) => request<void>('DELETE', `/events/${id}`),
  upcomingEvents: (days = 30) => request<UpcomingEvent[]>('GET', `/events/upcoming?days=${days}`),
}

export interface ContactInput {
  name: string
  relation: string | null
  email: string | null
  notes: string | null
}

export interface EventInput {
  contact_id: number
  event_type: EventType
  title: string | null
  calendar: CalendarType
  day: number
  month: number
  year: number | null
  /** null = use the user's default reminder days */
  reminder_days: number[] | null
}
