import { type ComponentProps, type FormEvent, type ReactNode, useState } from 'react'

const control = 'mt-1 w-full rounded border border-slate-400 bg-white px-3 py-2'

export function Field({ label, ...props }: { label: string } & ComponentProps<'input'>) {
  return (
    <label className="block text-sm font-medium">
      {label}
      <input className={control} {...props} />
    </label>
  )
}

export function Select({ label, ...props }: { label: string } & ComponentProps<'select'>) {
  return (
    <label className="block text-sm font-medium">
      {label}
      <select className={control} {...props} />
    </label>
  )
}

export function Button(props: ComponentProps<'button'>) {
  return (
    <button
      className="rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900 disabled:opacity-60"
      {...props}
    />
  )
}

export function ErrorMessage({ children }: { children: ReactNode }) {
  if (!children) return null
  return (
    <p role="alert" className="rounded border border-red-700 bg-red-50 p-3 text-red-900">
      {children}
    </p>
  )
}

type FormProps = {
  submitLabel: string
  onSubmit: (values: Record<string, string>) => Promise<unknown>
  children: ReactNode
}

/** A form that shows server errors and cannot be sent twice at once. */
export function Form({ submitLabel, onSubmit, children }: FormProps) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    setBusy(true)
    setError('')
    try {
      await onSubmit(Object.fromEntries(new FormData(form)) as Record<string, string>)
      form.reset()
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <ErrorMessage>{error}</ErrorMessage>
      {children}
      <Button disabled={busy}>{submitLabel}</Button>
    </form>
  )
}
