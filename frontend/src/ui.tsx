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

export function TextArea({ label, ...props }: { label: string } & ComponentProps<'textarea'>) {
  return (
    <label className="block text-sm font-medium">
      {label}
      <textarea className={control} rows={4} {...props} />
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

const button = 'rounded bg-blue-800 px-4 py-2 font-medium text-white hover:bg-blue-900 disabled:opacity-60'
export const linkButton = `inline-block ${button}`

export function Button(props: ComponentProps<'button'>) {
  return (
    <button className={button} {...props} />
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
  /** `data` is the full form, for files. `values` has one text value for each name. */
  onSubmit: (values: Record<string, string>, data: FormData) => Promise<unknown>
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
      const data = new FormData(form)
      await onSubmit(Object.fromEntries(data) as Record<string, string>, data)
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
