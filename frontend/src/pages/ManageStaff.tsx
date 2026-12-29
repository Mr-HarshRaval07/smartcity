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
    }
  }

  const active = departments.filter((department) => department.is_active)

  return (
    <div className="space-y-10">
      <h1 className="text-2xl font-semibold">Officers and departments</h1>
      <ErrorMessage>{error}</ErrorMessage>
      {isDemo && <p>The demo account can look at this page but not change it.</p>}

      <section className="grid gap-8 md:grid-cols-[2fr_1fr]">
        <div>
          <h2 className="text-lg font-semibold">Officers</h2>
          {officers.length === 0 && <p className="mt-2">No officers yet.</p>}
          <ul className="mt-2 divide-y divide-slate-300">
            {officers.map((officer) => (
              <li key={officer.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <span>
                  <strong>{officer.name}</strong> ({officer.department_name})
                  <br />
                  {officer.email}
                  {!officer.is_active && ' · Deactivated'}
                </span>
                <Button
                  aria-label={`${officer.is_active ? 'Deactivate' : 'Reactivate'} ${officer.name}`}
                  onClick={() => update(`admin/officers/${officer.id}/`, { is_active: !officer.is_active })}
                >
                  {officer.is_active ? 'Deactivate' : 'Reactivate'}
                </Button>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="mb-2 text-lg font-semibold">Add an officer</h2>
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

      <section className="grid gap-8 md:grid-cols-[2fr_1fr]">
        <div>
          <h2 className="text-lg font-semibold">Departments</h2>
          <ul className="mt-2 divide-y divide-slate-300">
            {departments.map((department) => (
              <li key={department.id} className="flex items-center justify-between py-3">
                <span>{department.name}{!department.is_active && ' · Closed'}</span>
                <Button
                  aria-label={`${department.is_active ? 'Close' : 'Reopen'} ${department.name}`}
                  onClick={() => update(`admin/departments/${department.id}/`, { is_active: !department.is_active })}
                >
                  {department.is_active ? 'Close' : 'Reopen'}
                </Button>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="mb-2 text-lg font-semibold">Add a department</h2>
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
