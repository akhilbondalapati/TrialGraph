import { useId, useState } from 'react'
import { useEntitySearch, useNeighbours } from '../api/hooks'
import { fmtInt } from '../lib/format'
import { directNodeKey, nodeTypeMeta } from '../lib/graph'
import { TypeDot } from './ui'

interface Option {
  key: string
  type: string
  name: string
  hint: string
}

/**
 * Combobox for choosing a graph node: entity search (names, synonyms, trade names,
 * identifiers), plus NCT ids, PMIDs and node keys typed directly.
 */
export function NodePicker({
  label,
  value,
  onSelect,
  placeholder = 'Drug, gene, disease, NCT id or PMID',
}: {
  label: string
  value: string | null
  onSelect: (key: string) => void
  placeholder?: string
}) {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const id = useId()
  const search = useEntitySearch(text)
  // resolve the current key to a readable label (limit=1 keeps the call cheap)
  const current = useNeighbours(value, { include_inferred: false })
  const currentLabel = current.data ? `${current.data.node.label} (${nodeTypeMeta(current.data.node.type).label.toLowerCase()})` : value

  const direct = directNodeKey(text)
  const options: Option[] = [
    ...(direct ? [{ key: direct, type: direct.split(':')[0], name: direct, hint: 'open directly' }] : []),
    ...(search.data?.results ?? [])
      .filter((h) => h.key !== direct)
      .map((h) => ({
        key: h.key,
        type: h.type,
        name: h.name,
        hint:
          (h.matched.toLowerCase() !== h.name.toLowerCase() ? `matched “${h.matched}” · ` : '') +
          `${fmtInt(h.trial_count)} trials`,
      })),
  ]

  function choose(o: Option) {
    onSelect(o.key)
    setText('')
    setOpen(false)
  }

  const listId = `${id}-list`
  const showList = open && text.trim().length >= 2
  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-ink-700">
        {label}
      </label>
      <input
        id={id}
        title={value ?? undefined}
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={showList && options[active] ? `${listId}-${active}` : undefined}
        value={text}
        placeholder={currentLabel ?? placeholder}
        onChange={(e) => {
          setText(e.target.value)
          setOpen(true)
          setActive(0)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setActive((a) => Math.min(a + 1, options.length - 1))
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setActive((a) => Math.max(a - 1, 0))
          } else if (e.key === 'Enter' && options[active]) {
            e.preventDefault()
            choose(options[active])
          } else if (e.key === 'Escape') setOpen(false)
        }}
        className="w-full rounded-md border border-ink-100 bg-white px-3 py-1.5 text-sm placeholder:text-ink-500 focus:border-accent-600"
      />
      {showList && (
        <ul id={listId} role="listbox" className="absolute z-20 mt-1 max-h-80 w-full overflow-auto rounded-md border border-ink-100 bg-white py-1 shadow-lg">
          {options.length === 0 && (
            <li className="px-3 py-2 text-sm text-ink-500">{search.isFetching ? 'Searching…' : 'No matching entity.'}</li>
          )}
          {options.map((o, i) => (
            <li
              key={o.key}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault()
                choose(o)
              }}
              onMouseEnter={() => setActive(i)}
              className={`flex cursor-pointer items-center gap-2 px-3 py-1.5 text-sm ${i === active ? 'bg-accent-50' : ''}`}
            >
              <TypeDot type={o.type} />
              <span className="truncate font-medium text-ink-900">{o.name}</span>
              <span className="ml-auto shrink-0 text-xs text-ink-500">
                {nodeTypeMeta(o.type).label} · {o.hint}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
