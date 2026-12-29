import { useCallback, useEffect, useState } from 'react'

import { api, type Department, type Officer } from '../api'
import { useAuth } from '../auth'
import { Button, ErrorMessage, Field, Form, Select } from '../ui'

export default function ManageStaff() {
  const [departments, setDepartments] = useState<Department[]>([])
  const [officers, setOfficers] = useState<Officer[]>([])
  const [error, setError] = useState('')
  const isDemo = useAuth().user?.is_demo

  const load = useCallback(async () => {
    try {
      const [newDepartments, newOfficers] = await Promise.all([
        api<Department[]>('admin/departments/'),
        api<Officer[]>('admin/officers/'),
      ])
      setDepartments(newDepartments)
      setOfficers(newOfficers)
    } catch (problem) {
      setError((problem as Error).message)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state changes only after the request
    void load()
  }, [load])

  async function update(path: string, data: object) {
    setError('')
    try {
      await api(path, 'PATCH', data)
      await load()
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
      {isDemo && <p className="card p-4 text-sm">The demo account can look at this page but not change it.</p>}

      <section className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
        <div className="card p-5">
          <h2 className="text-lg font-bold">Officers</h2>
          {officers.length === 0 && <p className="mt-2">No officers yet.</p>}
          <ul className="mt-2 divide-y divide-slate-200">
            {officers.map((officer) => (
              <li key={officer.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <span>
                  <strong>{officer.name}</strong>
                  <br />
                  <span className="text-sm break-all text-slate-600">{officer.email}{!officer.is_active && ' · Deactivated'}</span>
                </span>
                <span className="flex flex-wrap items-center gap-2">
                  <select
                    className="control w-auto py-2 text-sm"
                    style={{ marginTop: 0 }}
                    aria-label={`Department of ${officer.name}`}
                    disabled={isDemo}
                    value={officer.department}
                    onChange={(event) => update(`admin/officers/${officer.id}/`, { department: Number(event.target.value) })}
                  >
                    {departments
                      .filter((department) => department.is_active || department.id === officer.department)
                      .map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}
                  </select>
                  <Button
                    look="quiet"
                    disabled={isDemo}
                    aria-label={`${officer.is_active ? 'Deactivate' : 'Reactivate'} ${officer.name}`}
                    onClick={() => update(`admin/officers/${officer.id}/`, { is_active: !officer.is_active })}
                  >
                    {officer.is_active ? 'Deactivate' : 'Reactivate'}
                  </Button>
                </span>
              </li>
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
                  onClick={() => update(`admin/departments/${department.id}/`, { is_active: !department.is_active })}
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
          </Form>
        </div>
      </section>
    </div>
  )
}
