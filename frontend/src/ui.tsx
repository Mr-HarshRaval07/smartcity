import { CircleAlert, Eye, EyeOff, ImagePlus, LoaderCircle } from 'lucide-react'
import { type ComponentProps, type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'

export function usePageTitle(title: string) {
  useEffect(() => { document.title = `${title} · SmartCity` }, [title])
}

const labelStyle = 'block text-sm font-semibold text-slate-800'

export function Field({ label, ...props }: { label: string } & ComponentProps<'input'>) {
  return (
    <label className={labelStyle}>
      {label}
      <input className="control" {...props} />
    </label>
  )
}

export function PasswordField({ label, ...props }: { label: string } & ComponentProps<'input'>) {
  const [visible, setVisible] = useState(false)
  const Icon = visible ? EyeOff : Eye
  return (
    <div className="relative">
      <label className={labelStyle}>
        {label}
        <input className="control pr-12" {...props} type={visible ? 'text' : 'password'} />
      </label>
      <button
        type="button"
        className="absolute right-1 bottom-1 grid size-10 place-items-center rounded-md text-slate-600 hover:text-slate-900"
        aria-label={visible ? 'Hide typed text' : 'Show typed text'}
        onClick={() => setVisible(!visible)}
      >
        <Icon size={20} aria-hidden />
      </button>
    </div>
  )
}

export function TextArea({ label, ...props }: { label: string } & ComponentProps<'textarea'>) {
  return (
    <label className={labelStyle}>
      {label}
      <textarea className="control" rows={4} {...props} />
    </label>
  )
}

export function Select({ label, ...props }: { label: string } & ComponentProps<'select'>) {
  return (
    <label className={labelStyle}>
      {label}
      <select className="control" {...props} />
    </label>
  )
}

/** Choose or drop photos, with previews. The server checks the files again. */
export function PhotoField({ label, required }: { label: string; required?: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const [previews, setPreviews] = useState<string[]>([])

  useEffect(() => () => previews.forEach((url) => URL.revokeObjectURL(url)), [previews])
  useEffect(() => {
    const form = input.current?.form
    const clear = () => setPreviews([])
    form?.addEventListener('reset', clear)
    return () => form?.removeEventListener('reset', clear)
  }, [])

  return (
    <div>
      <label className={labelStyle}>
        {label}
        <span className="relative mt-1.5 flex flex-col items-center gap-1 rounded-xl border-2 border-dashed border-slate-400 bg-slate-50 px-4 py-6 text-center font-normal transition focus-within:border-brand-600 focus-within:ring-2 focus-within:ring-brand-600 hover:border-brand-600 hover:bg-brand-50">
          <ImagePlus size={26} aria-hidden className="text-brand-700" />
          <span aria-hidden>Choose photos or drop them here</span>
          <input
            ref={input}
            className="absolute inset-0 w-full cursor-pointer opacity-0"
            name="photos"
            type="file"
            accept="image/jpeg,image/png"
            multiple
            required={required}
            onChange={(event) => setPreviews(Array.from(event.target.files ?? [], (file) => URL.createObjectURL(file)))}
          />
        </span>
      </label>
      {/* Always present, because screen readers only announce changes inside an existing area. */}
      <div role="status">
        {previews.length > 0 && <div className="mt-3 flex flex-wrap gap-2">
          {previews.map((url, index) => (
            <img key={url} src={url} alt={`Chosen photo ${index + 1}`} className="size-20 rounded-lg border border-slate-300 object-cover" />
          ))}
          <span className="self-end text-sm text-slate-600">{previews.length} chosen</span>
        </div>}
      </div>
    </div>
  )
}

export function Button({ look = 'primary', ...props }: { look?: 'primary' | 'accent' | 'quiet' | 'danger' } & ComponentProps<'button'>) {
  return <button className={`btn btn-${look}`} {...props} />
}

export function ErrorMessage({ children }: { children: ReactNode }) {
  if (!children) return null
  return (
    <p role="alert" className="flex gap-2 rounded-lg border border-red-300 bg-red-50 p-3 text-red-900">
      <CircleAlert size={20} aria-hidden className="mt-0.5 shrink-0" />
      <span className="min-w-0">{children}</span>
    </p>
  )
}

/** Grey shapes in place of content that is still loading. */
export function Loading({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" className="space-y-3">
      <span className="sr-only">Loading…</span>
      {Array.from({ length: rows }, (_, row) => (
        <div key={row} className="h-20 animate-pulse rounded-2xl bg-slate-200" />
      ))}
    </div>
  )
}

type FormProps = {
  submitLabel: string
  look?: ComponentProps<typeof Button>['look']
  /** `data` is the full form, for files. `values` has one text value for each name. */
  onSubmit: (values: Record<string, string>, data: FormData) => Promise<unknown>
  children: ReactNode
}

/** A form that shows server errors and cannot be sent twice at once. */
export function Form({ submitLabel, look, onSubmit, children }: FormProps) {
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
      {children}
      <ErrorMessage>{error}</ErrorMessage>
      <Button look={look} disabled={busy} style={{ width: '100%' }}>
        {busy && <LoaderCircle size={18} aria-hidden className="animate-spin" />}
        {submitLabel}
      </Button>
    </form>
  )
}
