import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import Brand from './Brand'

/** Frame for the pages outside the app: sign-in, registration, invites and password reset. */
export default function AuthPage({ title, intro, children, footer }) {
  useEffect(() => { document.title = `${title} | CIS Audit` }, [title])
  return (
    <div className="flex min-h-dvh flex-col border-t-4 border-accent px-4 py-8 sm:py-14">
      <main className="mx-auto w-full max-w-md">
        <Link to="/" className="mb-8 inline-block rounded"><Brand /></Link>
        <h1>{title}</h1>
        {intro && <p className="mt-1.5 text-soft">{intro}</p>}
        <div className="panel mt-6 p-6">{children}</div>
        {footer && <p className="mt-5 text-soft">{footer}</p>}
      </main>
    </div>
  )
}
