import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { api, errorMessage, type Contact } from '../api'
import { Card, ErrorBox } from '../components/ui'
import { useToast } from '../useToast'
import { EVENT_TYPE_ICONS, eventLabel, formatEventDate, formatReminderDays } from '../format'

export function ContactsPage() {
  const [contacts, setContacts] = useState<Contact[] | null>(null)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const toast = useToast()

  useEffect(() => {
    let cancelled = false
    api
      .listContacts()
      .then((data) => !cancelled && setContacts(data))
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
    }
  }, [])

  const filtered = useMemo(() => {
    const term = search.trim()
    if (!contacts || !term) {
      return contacts
    }
    return contacts.filter(
      (contact) => contact.name.includes(term) || (contact.relation ?? '').includes(term),
    )
  }, [contacts, search])

  async function handleDelete(contact: Contact) {
    const events = contact.events.length
    const warning =
      events === 0 ? '' : events === 1 ? '\nיימחק גם האירוע שברשימה.' : `\nיימחקו גם ${events} האירועים שברשימה.`
    if (!window.confirm(`למחוק את איש הקשר ${contact.name}?${warning}`)) {
      return
    }
    try {
      await api.deleteContact(contact.id)
      setContacts((current) => current?.filter((c) => c.id !== contact.id) ?? null)
      toast.success(`${contact.name} נמחק.`)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">אנשי קשר</h1>
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          {contacts && contacts.length > 0 && (
            <input
              type="search"
              placeholder="חיפוש לפי שם או קשר"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 shadow-sm outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100 sm:w-64"
            />
          )}
          <AddContactLink />
        </div>
      </div>

      <ErrorBox>{error}</ErrorBox>

      {contacts === null && !error && <p className="text-slate-500">טוען...</p>}

      {contacts?.length === 0 && (
        <Card className="text-center text-slate-600">
          <div className="text-4xl" aria-hidden>
            👥
          </div>
          <p className="mt-2">עדיין אין אנשי קשר.</p>
          <p className="mt-1 text-sm text-slate-500">מוסיפים איש קשר, ואחר כך את האירועים שלו.</p>
          <div className="mt-4">
            <AddContactLink />
          </div>
        </Card>
      )}

      {filtered && contacts && contacts.length > 0 && filtered.length === 0 && (
        <p className="text-slate-500">לא נמצאו אנשי קשר שמתאימים לחיפוש.</p>
      )}

      <ul className="space-y-3">
        {filtered?.map((contact) => (
          <li key={contact.id}>
            <ContactCard contact={contact} onDelete={() => handleDelete(contact)} />
          </li>
        ))}
      </ul>
    </div>
  )
}

function AddContactLink() {
  return (
    <Link
      to="/contacts/new"
      className="inline-block rounded-lg bg-rose-600 px-4 py-2 font-medium text-white hover:bg-rose-700"
    >
      + איש קשר חדש
    </Link>
  )
}

function ContactCard({ contact, onDelete }: { contact: Contact; onDelete: () => void }) {
  return (
    <Card className="p-4">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold">{contact.name}</h2>
            {contact.relation && (
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                {contact.relation}
              </span>
            )}
          </div>
          {contact.notes && (
            <p className="mt-1 line-clamp-2 whitespace-pre-line text-sm text-slate-500">{contact.notes}</p>
          )}
        </div>
        <div className="flex shrink-0 gap-1">
          <Link
            to={`/contacts/${contact.id}/edit`}
            className="rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            עריכה
          </Link>
          <button
            onClick={onDelete}
            className="rounded-lg px-2 py-1 text-sm text-slate-400 hover:bg-red-50 hover:text-red-600"
          >
            מחיקה
          </button>
        </div>
      </div>

      {contact.events.length === 0 ? (
        <p className="mt-3 text-sm text-slate-400">אין אירועים.</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100 border-t border-slate-100">
          {contact.events.map((event) => (
            <li key={event.id}>
              <Link
                to={`/events/${event.id}/edit`}
                title="עריכת האירוע"
                className="-mx-2 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg px-2 py-2 text-sm hover:bg-slate-50"
              >
                <span aria-hidden>{EVENT_TYPE_ICONS[event.event_type]}</span>
                <span className="font-medium">{eventLabel(event)}</span>
                <span className="text-slate-600">{formatEventDate(event)}</span>
                <span className="rounded bg-slate-50 px-1.5 text-xs text-slate-500">
                  {event.calendar === 'hebrew' ? 'לוח עברי' : 'לוח לועזי'}
                </span>
                <span className="ms-auto text-xs text-slate-500">🔔 {formatReminderDays(event.reminder_days)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      <Link
        to={`/contacts/${contact.id}/events/new`}
        className="mt-2 inline-block text-sm font-medium text-rose-600 hover:underline"
      >
        + אירוע
      </Link>
    </Card>
  )
}
