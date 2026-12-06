// Choosing a year from a list that starts at this year and goes back.
// Typing filters the list: Hebrew years by letters (תשנה, תשנ"ה), Gregorian years by numbers.

import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import type { CalendarType } from '../api'
import { hebrewNumeral } from '../format'

export const MIN_GREGORIAN_YEAR = 1900
export const MIN_HEBREW_YEAR = 5660

const INPUT_CLASSES =
  'block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 pe-9 shadow-sm outline-none focus:border-rose-400 focus:ring-2 focus:ring-rose-100'

const FINAL_LETTERS: Record<string, string> = { ך: 'כ', ם: 'מ', ן: 'נ', ף: 'פ', ץ: 'צ' }

/** Letters and digits only, with final letters written as regular ones. */
function normalize(text: string): string {
  const clean = text
    .replace(/[^0-9א-ת]/g, '')
    .replace(/[ךםןףץ]/g, (letter) => FINAL_LETTERS[letter])
  // "התשנה" is the same as "תשנה"
  return clean.startsWith('הת') ? clean.slice(1) : clean
}

/** The current Hebrew year, e.g. 5787. */
export function currentHebrewYear(): number {
  try {
    const text = new Intl.DateTimeFormat('en-u-ca-hebrew', { year: 'numeric' }).format(new Date())
    const year = parseInt(text.replace(/\D/g, ''), 10)
    if (year > 5000) return year
  } catch {
    // Older browsers: fall through to the estimate below
  }
  // The Hebrew year changes in the autumn
  const now = new Date()
  return now.getFullYear() + (now.getMonth() >= 8 ? 3761 : 3760)
}

type YearOption = { value: number; label: string; search: string[] }

function buildOptions(calendar: CalendarType): YearOption[] {
  const options: YearOption[] = []
  if (calendar === 'hebrew') {
    for (let year = currentHebrewYear(); year >= MIN_HEBREW_YEAR; year--) {
      const label = hebrewNumeral(year)
      options.push({ value: year, label, search: [normalize(label), String(year)] })
    }
  } else {
    for (let year = new Date().getFullYear(); year >= MIN_GREGORIAN_YEAR; year--) {
      options.push({ value: year, label: String(year), search: [String(year)] })
    }
  }
  return options
}

export function YearPicker({
  calendar,
  value,
  onChange,
}: {
  calendar: CalendarType
  /** The year as a number in a string, or '' for no year. */
  value: string
  onChange: (value: string) => void
}) {
  const id = useId()
  const listId = `${id}-list`
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)

  const options = useMemo(() => buildOptions(calendar), [calendar])
  const selected = options.find((option) => String(option.value) === value) ?? null
  const needle = normalize(query)
  const shown = needle ? options.filter((option) => option.search.some((text) => text.includes(needle))) : options

  // Show the highlighted year in the list
  useEffect(() => {
    if (!open) return
    listRef.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: 'nearest' })
  }, [open, active])

  function openList() {
    setQuery('')
    const index = selected ? options.indexOf(selected) : 0
    setActive(Math.max(index, 0))
    setOpen(true)
  }

  function choose(option: YearOption | null) {
    onChange(option === null ? '' : String(option.value))
    setQuery('')
    setOpen(false)
  }

  function handleBlur() {
    // A year typed in full is chosen even without clicking it
    if (needle) {
      const exact = options.find((option) => option.search[0] === needle || String(option.value) === needle)
      if (exact) onChange(String(exact.value))
    }
    setQuery('')
    setOpen(false)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      if (!open) return openList()
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((index) => Math.min(Math.max(index + step, 0), shown.length - 1))
    } else if (event.key === 'Enter' && open) {
      event.preventDefault()
      if (shown[active]) choose(shown[active])
    } else if (event.key === 'Escape' && open) {
      event.preventDefault()
      setQuery('')
      setOpen(false)
    }
  }

  const placeholder = calendar === 'hebrew' ? 'בחירה או הקלדה, למשל תשנ״ה' : 'בחירה או הקלדה, למשל 1995'

  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">
        שנה
      </label>
      <div className="relative">
        <input
          ref={inputRef}
          id={id}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && shown[active] ? `${id}-${shown[active].value}` : undefined}
          autoComplete="off"
          className={INPUT_CLASSES}
          placeholder={placeholder}
          value={open ? query : (selected?.label ?? '')}
          onFocus={openList}
          onClick={() => !open && openList()}
          onBlur={handleBlur}
          onKeyDown={handleKeyDown}
          onChange={(event) => {
            setQuery(event.target.value)
            setActive(0)
            setOpen(true)
          }}
        />
        {selected && !open && (
          <button
            type="button"
            aria-label="ניקוי השנה"
            title="ניקוי השנה"
            className="absolute inset-y-0 end-0 px-3 text-slate-400 hover:text-slate-700"
            onClick={() => choose(null)}
          >
            ✕
          </button>
        )}
      </div>

      {open && (
        <ul
          ref={listRef}
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
        >
          {shown.length === 0 && <li className="px-3 py-2 text-sm text-slate-500">לא נמצאה שנה כזו.</li>}
          {shown.map((option, index) => {
            const isSelected = option === selected
            return (
              <li
                key={option.value}
                id={`${id}-${option.value}`}
                data-index={index}
                role="option"
                aria-selected={isSelected}
                // Keep the focus in the input so the click is not lost
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose(option)}
                onMouseEnter={() => setActive(index)}
                className={`cursor-pointer px-3 py-1.5 ${index === active ? 'bg-rose-50' : ''} ${
                  isSelected ? 'font-semibold text-rose-700' : 'text-slate-800'
                }`}
              >
                {option.label}
              </li>
            )
          })}
        </ul>
      )}

      <span className="mt-1 block text-xs text-slate-500">לא חובה. בלי שנה לא יוצג גיל.</span>
    </div>
  )
}
