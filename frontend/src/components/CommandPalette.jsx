import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Dialog } from './ui'

/** Ctrl+K or Cmd+K: jump to a page by typing part of its name. */
export default function CommandPalette({ pages }) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(0)
  const navigate = useNavigate()
  const matches = pages.filter(page => page.label.toLowerCase().includes(query.trim().toLowerCase()))

  useEffect(() => {
    const onKey = event => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setQuery('')
        setSelected(0)
        setOpen(current => !current)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const go = page => {
    if (!page) return
    setOpen(false)
    navigate(page.to)
  }

  const onKeyDown = event => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key]
    if (step && matches.length) {
      event.preventDefault()
      setSelected(index => (index + step + matches.length) % matches.length)
    }
    if (event.key === 'Enter') go(matches[selected])
  }

  return (
    <Dialog open={open} onClose={() => setOpen(false)} title="Go to page" className="max-w-md">
      <input autoFocus className="input" placeholder="Type a page name" value={query} onKeyDown={onKeyDown}
        role="combobox" aria-expanded="true" aria-controls="palette-list" aria-label="Page name"
        aria-activedescendant={matches[selected] && `palette-${selected}`}
        onChange={event => { setQuery(event.target.value); setSelected(0) }} />
      <ul id="palette-list" role="listbox" aria-label="Pages" className="mt-3 max-h-72 overflow-y-auto">
        {matches.map((page, index) => (
          <li key={page.to} id={`palette-${index}`} role="option" aria-selected={index === selected} onClick={() => go(page)}
            className={`flex cursor-pointer items-center gap-3 rounded-md px-3 py-2.5 ${index === selected ? 'bg-accent/15' : 'hover:bg-sunken'}`}>
            <page.icon size={17} className="text-soft" aria-hidden />{page.label}
          </li>
        ))}
      </ul>
      {!matches.length && <p className="px-3 py-2 text-soft">No page matches "{query}".</p>}
    </Dialog>
  )
}
