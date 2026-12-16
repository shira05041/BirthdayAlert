// Add a contact (/contacts/new) or edit one (/contacts/:id/edit).

import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api, errorMessage } from '../api'
import { Button, Card, ErrorBox, Field, TextArea } from '../components/ui'
import { useToast } from '../useToast'

const RELATION_SUGGESTIONS = ['משפחה', 'חברים', 'עבודה', 'שכנים']

export function ContactFormPage() {
  const params = useParams()
  const contactId = params.id === undefined ? null : Number(params.id)
  const isEdit = contactId !== null
  const navigate = useNavigate()
  const toast = useToast()

  const [name, setName] = useState('')
  const [relation, setRelation] = useState('')
  const [email, setEmail] = useState('')
  const [notes, setNotes] = useState('')
  const [loaded, setLoaded] = useState(!isEdit)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (contactId === null) {
      return
    }
    let cancelled = false
    api
      .getContact(contactId)
      .then((contact) => {
        if (cancelled) return
        setName(contact.name)
        setRelation(contact.relation ?? '')
        setEmail(contact.email ?? '')
        setNotes(contact.notes ?? '')
        setLoaded(true)
      })
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
    }
  }, [contactId])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (!name.trim()) {
      setError('צריך למלא שם.')
      return
    }
    const data = {
      name: name.trim(),
      relation: relation.trim() || null,
      email: email.trim() || null,
      notes: notes.trim() || null,
    }
    setBusy(true)
    try {
      if (contactId === null) {
        await api.createContact(data)
      } else {
        await api.updateContact(contactId, data)
      }
      toast.success(contactId === null ? 'איש הקשר נוסף.' : 'איש הקשר נשמר.')
      navigate('/contacts')
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-lg space-y-4">
      <h1 className="text-2xl font-bold">{isEdit ? 'עריכת איש קשר' : 'איש קשר חדש'}</h1>
      <Card>
        {!loaded && !error ? (
          <p className="text-slate-500">טוען...</p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <Field
              label="שם"
              required
              maxLength={100}
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Field
              label="קשר"
              hint="לא חובה. אפשר לבחור מהרשימה או לכתוב משהו אחר."
              maxLength={50}
              list="relation-suggestions"
              value={relation}
              onChange={(e) => setRelation(e.target.value)}
            />
            <datalist id="relation-suggestions">
              {RELATION_SUGGESTIONS.map((option) => (
                <option key={option} value={option} />
              ))}
            </datalist>
            <Field
              label="מייל"
              hint="לא חובה. אם ממלאים, מייל התזכורת ליום הולדת או ליום נישואין יכלול קישור לשליחת ברכה."
              type="email"
              dir="ltr"
              autoComplete="off"
              maxLength={255}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <TextArea
              label="הערות"
              hint="לא חובה."
              maxLength={2000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
            <ErrorBox>{error}</ErrorBox>
            <div className="flex gap-2">
              <Button type="submit" disabled={busy || !loaded}>
                {busy ? 'שומרים...' : 'שמירה'}
              </Button>
              <Link
                to="/contacts"
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-slate-100"
              >
                ביטול
              </Link>
            </div>
          </form>
        )}
      </Card>
    </div>
  )
}
