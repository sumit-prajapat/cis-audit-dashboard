import { useRef, useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { Button } from './ui'

/** Text to copy, such as a command or a token. Secrets stay hidden until asked for. */
export default function CopyField({ value, label, secret }) {
  const input = useRef(null)
  const [copied, setCopied] = useState(false)
  const [visible, setVisible] = useState(!secret)

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // The browser blocked clipboard access. Select the text, so that Ctrl+C works.
      setVisible(true)
      input.current.focus()
      input.current.select()
    }
  }
  return (
    <div className="flex flex-wrap gap-2 sm:flex-nowrap">
      <input ref={input} readOnly aria-label={label} type={visible ? 'text' : 'password'} value={value} autoComplete="off"
        className="input min-w-0 flex-1 bg-sunken font-mono text-sm" onFocus={event => event.target.select()} />
      {secret && <Button variant="quiet" onClick={() => setVisible(!visible)}>{visible ? 'Hide' : 'Show'}</Button>}
      <Button variant="quiet" onClick={copy}>{copied ? <Check size={16} aria-hidden /> : <Copy size={16} aria-hidden />}{copied ? 'Copied' : 'Copy'}</Button>
    </div>
  )
}
