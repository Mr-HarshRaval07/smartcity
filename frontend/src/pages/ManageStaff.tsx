import { useCallback, useEffect, useState } from 'react'

import { api, type CategoryDepartment, type Department, type Officer, type StaffChange } from '../api'
import { useAuth } from '../auth'
import { showTime } from '../format'
import { Button, ErrorMessage, Field, Form, Select, usePageTitle } from '../ui'

type Update = (path: string, data: object, done: string) => Promise<void>

const complaints = (count: number) => `${count} open complaint${count === 1 ? '' : 's'}`

/** Choosing changes nothing yet. Only the button that then appears saves it. */
function DepartmentChoice({ of, verb, current, departments, disabled, onSave }: {
  of: string
  verb: string
  current: number
  departments: Department[]
  disabled?: boolean
  onSave: (department: Department) => Promise<void>
}) {
  const [choice, setChoice] = useState(current)
  const [saving, setSaving] = useState(false)
  const from = departments.find((department) => department.id === current)
  const to = departments.find((department) => department.id === choice)

  async function save() {
    setSaving(true)
    await onSave(to!)
    setSaving(false)
  }

  return (
    <div className="space-y-2">
      <select
        className="control w-auto py-2 text-sm"
        style={{ marginTop: 0 }}
        aria-label={`Department of ${of}`}
        disabled={disabled}
        value={choice}
        onChange={(event) => setChoice(Number(event.target.value))}
      >
        {departments
          .filter((department) => department.is_active || department.id === current)
          .map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}
      </select>
      <div role="status">
        {to && choice !== current && (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span>From {from?.name} to <strong>{to.name}</strong>. Not saved yet.</span>
            <Button disabled={saving} onClick={save}>{verb}</Button>
            <Button look="quiet" disabled={saving} onClick={() => setChoice(current)}>Cancel</Button>
          </div>
        )}
      </div>
    </div>
  )
}

function OfficerRow({ officer, departments, disabled, update }: {
  officer: Officer
  departments: Department[]
  disabled?: boolean
  update: Update
}) {
  const [leaving, setLeaving] = useState(false)
  const active = officer.active_work ?? 0
  const proofs = officer.proofs_waiting ?? 0
  const path = `admin/officers/${officer.id}/`

  async function deactivate() {
    setLeaving(false)
    await update(path, { is_active: false, ...(active && { hand_over: true }) }, `${officer.name} is deactivated.`)
  }

  return (
    <li className="space-y-3 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <span>
          <strong>{officer.name}</strong>
          <br />
          <span className="text-sm break-all text-slate-600">{officer.email}{!officer.is_active && ' · Deactivated'}</span>
          <br />
          <span className="text-sm text-slate-600">
            {complaints(active)}{proofs > 0 && `, ${proofs} proof${proofs === 1 ? '' : 's'} to review`}
          </span>
        </span>
        <span className="flex flex-wrap items-start gap-2">
          {active + proofs > 0 ? (
            <span className="max-w-56 py-2 text-sm">
              {officer.department_name}. Cannot move while complaints are open.
            </span>
          ) : (
            <DepartmentChoice
              key={officer.department}
              of={officer.name}
              verb="Move officer"
              current={officer.department}
              departments={departments}
              disabled={disabled}
              onSave={(to) => update(path, { department: to.id }, `${officer.name} moved to ${to.name}.`)}
            />
          )}
          {officer.is_active ? (
            <Button
              look="quiet"
              disabled={disabled}
              aria-label={`Deactivate ${officer.name}`}
              aria-expanded={active + proofs > 0 ? leaving : undefined}
              onClick={() => (active + proofs > 0 ? setLeaving(!leaving) : deactivate())}
            >
              Deactivate
            </Button>
          ) : (
            <>
              {active > 0 && <Button disabled={disabled} onClick={deactivate}>Hand over {complaints(active)}</Button>}
              <Button
                look="quiet"
                disabled={disabled}
                aria-label={`Reactivate ${officer.name}`}
                onClick={() => update(path, { is_active: true }, `${officer.name} is active again.`)}
              >
                Reactivate
              </Button>
            </>
          )}
        </span>
      </div>
      <div role="status">
        {leaving && (
          <div className="space-y-3 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm">
            {proofs > 0 ? (
              <p>Approve or return the proof from {officer.name} first. You can find it on the dashboard under the status Proof submitted.</p>
            ) : (
              <p>
                {officer.name} has {complaints(active)}. They go back to the {officer.department_name} queue and are given
                to other officers automatically. The deadlines stay the same.
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              {proofs === 0 && <Button look="danger" onClick={deactivate}>Hand over and deactivate</Button>}
              <Button look="quiet" onClick={() => setLeaving(false)}>Cancel</Button>
            </div>
          </div>
        )}
      </div>
    </li>
  )
}

export default function ManageStaff() {
  const [departments, setDepartments] = useState<Department[]>([])
  const [officers, setOfficers] = useState<Officer[]>([])
  const [categories, setCategories] = useState<CategoryDepartment[]>([])
  const [changes, setChanges] = useState<StaffChange[]>([])
  const [error, setError] = useState('')
  const [done, setDone] = useState('')
  usePageTitle('Staff')
  const isDemo = useAuth().user?.is_demo

  const load = useCallback(async () => {
    try {
      const [newDepartments, newOfficers, newCategories, newChanges] = await Promise.all([
        api<Department[]>('admin/departments/'),
        api<Officer[]>('admin/officers/'),
        api<CategoryDepartment[]>('admin/categories/'),
        api<StaffChange[]>('admin/changes/'),
      ])
      setDepartments(newDepartments)
      setOfficers(newOfficers)
      setCategories(newCategories)
      setChanges(newChanges)
    } catch (problem) {
      setError((problem as Error).message)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state changes only after the request
    void load()
  }, [load])

  const update: Update = async (path, data, message) => {
    setError('')
    setDone('')
    try {
      await api(path, 'PATCH', data)
      await load()
      setDone(message)
    } catch (problem) {
      setError((problem as Error).message)
      document.documentElement.scrollTop = 0 // The message is at the top.
    }
  }

  const active = departments.filter((department) => department.is_active)

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold tracking-tight">Officers and departments</h1>
      <ErrorMessage>{error}</ErrorMessage>
      <p role="status" className="sr-only">{done}</p>
      {isDemo && <p className="card p-4 text-sm">The demo account can look at this page but not change it.</p>}

      <section className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
        <div className="card p-5">
          <h2 className="text-lg font-bold">Officers</h2>
          {officers.length === 0 && <p className="mt-2">No officers yet.</p>}
          <ul className="mt-2 divide-y divide-slate-200">
            {officers.map((officer) => (
              <OfficerRow key={officer.id} officer={officer} departments={departments} disabled={isDemo} update={update} />
            ))}
          </ul>
        </div>
        <div className="card p-5">
          <h2 className="mb-3 text-lg font-bold">Add an officer</h2>
          <Form
            submitLabel="Add officer"
            onSubmit={async (values) => {
              await api('admin/officers/', 'POST', values)
              await load()
            }}
          >
            <Field label="Officer name" name="name" maxLength={150} required />
            <Field label="Officer email" name="email" type="email" required />
            <Select label="Department" name="department" required>
              <option value="">Choose…</option>
              {active.map((department) => (
                <option key={department.id} value={department.id}>{department.name}</option>
              ))}
            </Select>
            <p className="text-sm">They will get an email with a link to choose a password.</p>
          </Form>
        </div>
      </section>

      <section className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
        <div className="card p-5">
          <h2 className="text-lg font-bold">Departments</h2>
          <ul className="mt-2 divide-y divide-slate-200">
            {departments.map((department) => (
              <li key={department.id} className="flex items-center justify-between py-3">
                <span>{department.name}{!department.is_active && ' · Closed'}</span>
                <Button
                  look="quiet"
                  disabled={isDemo}
                  aria-label={`${department.is_active ? 'Close' : 'Reopen'} ${department.name}`}
                  onClick={() => update(`admin/departments/${department.id}/`, { is_active: !department.is_active }, `${department.name} is ${department.is_active ? 'closed' : 'open again'}.`)}
                >
                  {department.is_active ? 'Close' : 'Reopen'}
                </Button>
              </li>
            ))}
          </ul>
        </div>
        <div className="card p-5">
          <h2 className="mb-3 text-lg font-bold">Add a department</h2>
          <Form
            submitLabel="Add department"
            onSubmit={async (values) => {
              await api('admin/departments/', 'POST', values)
              await load()
            }}
          >
            <Field label="Department name" name="name" maxLength={100} required />
            <p className="text-sm">Then give it a category below. Until then it receives no complaints.</p>
          </Form>
        </div>
      </section>

      <section className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
        <div className="card p-5">
          <h2 className="text-lg font-bold">Who handles each category</h2>
          <p className="mt-1 text-sm text-slate-600">
            Waiting and new complaints follow a change. Work that an officer already has stays with them.
          </p>
          <ul className="mt-2 divide-y divide-slate-200">
            {categories.map((category) => (
              <li key={category.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
                <span className="py-2">{category.name}</span>
                <DepartmentChoice
                  key={category.department}
                  of={category.name}
                  verb="Save department"
                  current={category.department}
                  departments={departments}
                  disabled={isDemo}
                  onSave={(to) => update(`admin/categories/${category.id}/`, { department: to.id }, `${category.name} moved to ${to.name}.`)}
                />
              </li>
            ))}
          </ul>
        </div>
        <div className="card p-5">
          <h2 className="text-lg font-bold">Recent changes</h2>
          {changes.length === 0 && <p className="mt-2 text-sm">No changes to show.</p>}
          {/* A long list scrolls, so it can be reached with the keyboard too. */}
          <ul className="mt-3 max-h-96 space-y-3 overflow-y-auto text-sm" tabIndex={0} aria-label="Recent changes">
            {changes.map((change) => (
              <li key={change.id}>
                <span className="block break-words">{change.note}</span>
                <span className="text-slate-600">{showTime(change.created_at)} · {change.admin}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  )
}
