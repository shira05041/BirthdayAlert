// User management, for admins: who is registered, block, delete, resend links, and the audit log.
// The admin sees only account details and counts, never a user's contacts or events.

import { useCallback, useEffect, useState } from 'react'
import { Navigate } from 'react-router'
import {
  ApiError,
  api,
  errorMessage,
  type AdminStats,
  type AdminUser,
  type AuditEntry,
  type Page,
  type UserStatus,
} from '../api'
import { Card, ErrorBox } from '../components/ui'
import { useAuth } from '../useAuth'
import { useToast } from '../useToast'

const PAGE_SIZE = 25

const STATUS_OPTIONS: { value: UserStatus; label: string }[] = [
  { value: 'all', label: 'כולם' },
  { value: 'verified', label: 'מאומתים' },
  { value: 'unverified', label: 'לא מאומתים' },
  { value: 'blocked', label: 'חסומים' },
]

const ACTION_LABELS: Record<AuditEntry['action'], string> = {
  block: 'חסימה',
  unblock: 'שחרור חסימה',
  delete: 'מחיקה',
  resend_verification: 'שליחה חוזרת של קישור אימות',
  send_reset: 'שליחת קישור לאיפוס סיסמה',
}

// The server's answers to refused actions, in Hebrew
const DETAIL_MESSAGES: Record<string, string> = {
  'Cannot change your own account here': 'אי אפשר לבצע את הפעולה הזאת על החשבון שלך.',
  'Cannot change an admin': 'אי אפשר לחסום או למחוק מנהל. קודם צריך להסיר אותו מרשימת המנהלים.',
  'The email does not match': 'המייל שהוקלד לא תואם. החשבון לא נמחק.',
  'Already verified': 'המייל של המשתמש כבר מאומת.',
  'User is blocked': 'המשתמש חסום. קודם צריך לשחרר את החסימה.',
}

function adminError(err: unknown): string {
  if (err instanceof ApiError && typeof err.detail === 'string' && DETAIL_MESSAGES[err.detail]) {
    return DETAIL_MESSAGES[err.detail]
  }
  return errorMessage(err)
}

function formatDate(value: string | null): string {
  if (!value) {
    return '—'
  }
  // The server sends UTC; a value without a zone (SQLite) is UTC too
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  return date.toLocaleString('he-IL', { dateStyle: 'short', timeStyle: 'short' })
}

function StatTile({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
      <div className="text-2xl font-bold">{value}</div>
      <div className="text-sm text-slate-600">{label}</div>
    </div>
  )
}

function Stats({ refreshKey }: { refreshKey: number }) {
  const [stats, setStats] = useState<AdminStats | null>(null)

  useEffect(() => {
    let cancelled = false
    api.admin
      .stats()
      .then((data) => !cancelled && setStats(data))
      .catch(() => !cancelled && setStats(null))
    return () => {
      cancelled = true
    }
  }, [refreshKey])

  if (!stats) {
    return null
  }
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <StatTile label="משתמשים" value={stats.users} />
      <StatTile label="לא מאומתים" value={stats.unverified} />
      <StatTile label="חסומים" value={stats.blocked} />
      <StatTile label="תזכורות ב־30 יום" value={stats.reminders_sent_30_days} />
    </div>
  )
}

function StatusBadge({ user }: { user: AdminUser }) {
  const [label, classes] = !user.is_active
    ? ['חסום', 'bg-red-50 text-red-700']
    : user.email_verified
      ? ['מאומת', 'bg-green-50 text-green-700']
      : ['לא מאומת', 'bg-amber-50 text-amber-800']
  return (
    <span className="flex flex-wrap gap-1">
      <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${classes}`}>{label}</span>
      {user.is_admin && (
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">מנהל</span>
      )}
    </span>
  )
}

function ActionButton({
  onClick,
  danger,
  disabled,
  children,
}: {
  onClick: () => void
  danger?: boolean
  disabled?: boolean
  children: string
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`whitespace-nowrap text-sm hover:underline disabled:cursor-wait disabled:text-slate-400 disabled:no-underline ${danger ? 'text-red-600' : 'text-rose-700'}`}
    >
      {children}
    </button>
  )
}

function UsersTab({ onChanged }: { onChanged: () => void }) {
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<UserStatus>('all')
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<Page<AdminUser> | null>(null)
  const [error, setError] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  // The user whose action is waiting for the server; their buttons are disabled meanwhile
  const [busyId, setBusyId] = useState<number | null>(null)
  const toast = useToast()

  // Search after a short pause in typing
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search.trim())
      setOffset(0)
    }, 300)
    return () => clearTimeout(timer)
  }, [search])

  useEffect(() => {
    let cancelled = false
    api.admin
      .users({ q: query, status, offset, limit: PAGE_SIZE })
      .then((data) => !cancelled && setPage(data))
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
    }
  }, [query, status, offset, reloadKey])

  const run = useCallback(
    async (user: AdminUser, action: () => Promise<unknown>, success: string) => {
      setBusyId(user.id)
      try {
        await action()
        toast.success(success)
        setReloadKey((key) => key + 1)
        onChanged()
      } catch (err) {
        toast.error(adminError(err))
      } finally {
        setBusyId(null)
      }
    },
    [onChanged, toast],
  )

  function block(user: AdminUser) {
    if (window.confirm(`לחסום את ${user.email}? המשתמש ינותק מיד ולא יקבל תזכורות. הנתונים נשמרים.`)) {
      void run(user, () => api.admin.block(user.id), `${user.email} נחסם.`)
    }
  }

  function remove(user: AdminUser) {
    const typed = window.prompt(
      `מחיקה לצמיתות של ${user.email}, כולל ${user.contact_count} אנשי קשר ו־${user.event_count} אירועים.\nלאישור, יש להקליד את כתובת המייל:`,
    )
    if (typed === null) {
      return
    }
    void run(user, () => api.admin.deleteUser(user.id, typed.trim()), `${user.email} נמחק.`)
  }

  const pages = page ? Math.max(1, Math.ceil(page.total / PAGE_SIZE)) : 1
  const current = Math.floor(offset / PAGE_SIZE) + 1

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <input
          type="search"
          placeholder="חיפוש לפי מייל או שם"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 shadow-sm outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100"
        />
        <select
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as UserStatus)
            setOffset(0)
          }}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 shadow-sm"
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <ErrorBox>{error}</ErrorBox>

      {page === null ? (
        <p className="text-slate-500">טוען...</p>
      ) : page.items.length === 0 ? (
        <p className="text-slate-500">לא נמצאו משתמשים.</p>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
          <table className="w-full text-start text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2 text-start font-medium">משתמש</th>
                <th className="px-3 py-2 text-start font-medium">מצב</th>
                <th className="px-3 py-2 text-start font-medium">נרשם</th>
                <th className="px-3 py-2 text-start font-medium">כניסה אחרונה</th>
                <th className="px-3 py-2 text-start font-medium">אנשי קשר / אירועים</th>
                <th className="px-3 py-2 text-start font-medium">פעולות</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {page.items.map((user) => {
                const busy = busyId === user.id
                return (
                <tr key={user.id}>
                  <td className="px-3 py-2">
                    <div className="font-medium">{user.name}</div>
                    <div dir="ltr" className="text-end text-slate-500">
                      {user.email}
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <StatusBadge user={user} />
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">{formatDate(user.created_at)}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-slate-600">{formatDate(user.last_login_at)}</td>
                  <td className="px-3 py-2 text-slate-600">
                    {user.contact_count} / {user.event_count}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-x-3 gap-y-1">
                      {!user.email_verified && (
                        <ActionButton
                          disabled={busy}
                          onClick={() =>
                            void run(user, () => api.admin.resendVerification(user.id), `נשלח קישור אימות אל ${user.email}.`)
                          }
                        >
                          קישור אימות
                        </ActionButton>
                      )}
                      {user.is_active && (
                        <ActionButton
                          disabled={busy}
                          onClick={() =>
                            void run(user, () => api.admin.sendReset(user.id), `נשלח קישור לאיפוס סיסמה אל ${user.email}.`)
                          }
                        >
                          איפוס סיסמה
                        </ActionButton>
                      )}
                      {!user.is_admin &&
                        (user.is_active ? (
                          <ActionButton disabled={busy} onClick={() => block(user)}>
                            חסימה
                          </ActionButton>
                        ) : (
                          <ActionButton
                            disabled={busy}
                            onClick={() =>
                              void run(user, () => api.admin.unblock(user.id), `החסימה של ${user.email} שוחררה.`)
                            }
                          >
                            שחרור
                          </ActionButton>
                        ))}
                      {!user.is_admin && (
                        <ActionButton danger disabled={busy} onClick={() => remove(user)}>
                          מחיקה
                        </ActionButton>
                      )}
                    </div>
                  </td>
                </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {page && pages > 1 && (
        <div className="flex items-center justify-center gap-4 text-sm">
          <button
            disabled={offset === 0}
            onClick={() => setOffset(offset - PAGE_SIZE)}
            className="text-rose-700 hover:underline disabled:text-slate-400 disabled:no-underline"
          >
            הקודם
          </button>
          <span className="text-slate-600">
            עמוד {current} מתוך {pages} ({page.total} משתמשים)
          </span>
          <button
            disabled={current >= pages}
            onClick={() => setOffset(offset + PAGE_SIZE)}
            className="text-rose-700 hover:underline disabled:text-slate-400 disabled:no-underline"
          >
            הבא
          </button>
        </div>
      )}
    </div>
  )
}

function AuditTab() {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api.admin
      .audit(0, 100)
      .then((data) => !cancelled && setEntries(data.items))
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
    }
  }, [])

  if (error) {
    return <ErrorBox>{error}</ErrorBox>
  }
  if (entries === null) {
    return <p className="text-slate-500">טוען...</p>
  }
  if (entries.length === 0) {
    return <p className="text-slate-500">עוד לא בוצעו פעולות.</p>
  }
  return (
    <Card className="p-0">
      <ul className="divide-y divide-slate-100 text-sm">
        {entries.map((entry) => (
          <li key={entry.id} className="flex flex-wrap items-baseline gap-x-3 px-4 py-2">
            <span className="whitespace-nowrap text-slate-500">{formatDate(entry.created_at)}</span>
            <span className="font-medium">{ACTION_LABELS[entry.action] ?? entry.action}</span>
            <span dir="ltr" className="text-slate-700">
              {entry.target_email}
            </span>
            <span className="text-slate-500">
              על ידי <span dir="ltr">{entry.admin_email}</span>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export function AdminPage() {
  const { user } = useAuth()
  const [tab, setTab] = useState<'users' | 'audit'>('users')
  const [refreshKey, setRefreshKey] = useState(0)
  const refreshStats = useCallback(() => setRefreshKey((key) => key + 1), [])

  if (!user?.is_admin) {
    return <Navigate to="/" replace />
  }

  const tabClasses = (active: boolean) =>
    `rounded-lg px-3 py-1.5 text-sm font-medium ${active ? 'bg-rose-50 text-rose-700' : 'text-slate-600 hover:bg-slate-100'}`

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">ניהול משתמשים</h1>
      <Stats refreshKey={refreshKey} />
      <div className="flex gap-1">
        <button className={tabClasses(tab === 'users')} onClick={() => setTab('users')}>
          משתמשים
        </button>
        <button className={tabClasses(tab === 'audit')} onClick={() => setTab('audit')}>
          יומן פעולות
        </button>
      </div>
      {tab === 'users' ? <UsersTab onChanged={refreshStats} /> : <AuditTab />}
    </div>
  )
}
