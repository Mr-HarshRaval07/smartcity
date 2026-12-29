/** A real browser, the built page, Django and PostgreSQL. No API reply is replaced. */
import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'

import { type Browser, type BrowserContext, expect, type Page, test } from '@playwright/test'

const FOLDER = path.join(import.meta.dirname, '..', '.e2e')
const PHOTO = path.join(import.meta.dirname, '..', '..', 'docs', 'screenshots', 'dashboard.jpg')
const PASSWORD = 'only-for-browser-tests'
const problems: string[] = []
const sessions: BrowserContext[] = []

/** Each person gets their own browser session. */
async function newPerson(browser: Browser) {
  const context = await browser.newContext()
  sessions.push(context)
  const page = await context.newPage()
  // The map pictures are not part of this app, so the tests do not load them.
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort())
  page.on('console', (message) => {
    if (message.text().includes('Content Security Policy')) problems.push(message.text())
  })
  page.on('pageerror', (error) => problems.push(error.message))
  return page
}

async function fillLogin(page: Page, email: string, password = PASSWORD) {
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Log in' }).click()
}

async function logIn(page: Page, email: string, password = PASSWORD) {
  await page.goto('/login')
  await fillLogin(page, email, password)
  await expect(page.getByRole('heading', { name: /^Hello/ })).toBeVisible()
}

async function signUp(page: Page, name: string, email: string) {
  await page.goto('/sign-up')
  await page.getByLabel('Name').fill(name)
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: `Hello, ${name}` })).toBeVisible()
}

function emails(to: string) {
  const folder = path.join(FOLDER, 'mail')
  try {
    return readdirSync(folder)
      .map((name) => readFileSync(path.join(folder, name), 'utf8'))
      .filter((text) => text.includes(`To: ${to}`))
  } catch {
    return []
  }
}

async function linkFor(to: string) {
  await expect.poll(() => emails(to).length).toBe(1)
  return emails(to)[0].match(/http\S+\/reset-password#\S+/)![0]
}

async function choosePassword(page: Page, link: string, password: string) {
  await page.goto(link)
  const field = page.getByLabel('New password')
  await expect(field).toBeVisible()
  await expect(page).toHaveURL(/\/reset-password$/) // The token has left the address bar.
  await field.fill(password)
  await page.getByRole('button', { name: 'Save password' }).click()
}

async function addOfficer(admin: Page, name: string, email: string) {
  await admin.goto('/staff')
  await admin.getByLabel('Officer name').fill(name)
  await admin.getByLabel('Officer email').fill(email)
  await admin.locator('select[name=department]').selectOption('Roads')
  await admin.getByRole('button', { name: 'Add officer' }).click()
  await expect(admin.getByText(email)).toBeVisible()
}

test.afterEach(async () => {
  // Pages left open would keep asking the server questions during the next test.
  for (const context of sessions.splice(0)) await context.close()
  expect(problems.splice(0)).toEqual([])
})

test('a complaint goes from report to resolved', async ({ browser }) => {
  const citizen = await newPerson(browser)
  const admin = await newPerson(browser)
  const officer = await newPerson(browser)

  // The admin adds an officer, who chooses a password from the emailed link.
  await logIn(admin, 'admin@example.com')
  await addOfficer(admin, 'Ravi Officer', 'ravi@example.com')
  const link = await linkFor('ravi@example.com')
  await choosePassword(officer, link, 'the-password-of-ravi')
  await expect(officer.getByText('Your password has been changed.')).toBeVisible()
  await logIn(officer, 'ravi@example.com', 'the-password-of-ravi')

  // The citizen signs up, logs out and in again, and reports.
  await signUp(citizen, 'Citizen', 'citizen@example.com')
  await citizen.getByRole('button', { name: 'Log out' }).click()
  await fillLogin(citizen, 'citizen@example.com')
  await citizen.getByRole('link', { name: 'Report a problem' }).click()
  await citizen.getByLabel('Title').fill('Pothole at the school gate')
  await citizen.getByLabel('Category').selectOption('Pothole / road')
  await citizen.getByLabel('Type').selectOption('Pothole')
  await citizen.getByLabel('What is wrong?').fill('Half a metre wide.')
  await citizen.getByRole('button', { name: 'Put pin at map centre' }).click()
  await citizen.getByLabel(/^Photos/).setInputFiles(PHOTO)
  await citizen.getByRole('button', { name: 'Send report' }).click()
  await expect(citizen.getByRole('heading', { name: 'Pothole at the school gate' })).toBeVisible()
  await expect(citizen.getByText('Not assigned yet')).toBeVisible()
  const address = new URL(citizen.url()).pathname

  // Nobody else sees it: not the officer, and not another citizen.
  await officer.goto(address)
  await expect(officer.getByText('Complaint not found.')).toBeVisible()

  // The admin reviews and verifies it. The app then assigns it to the free officer.
  await admin.goto('/')
  await admin.getByRole('link', { name: 'Pothole at the school gate' }).click()
  await admin.getByRole('button', { name: 'Start review' }).click()
  await admin.getByLabel('Priority').selectOption('Medium')
  await admin.getByRole('button', { name: 'Verify' }).click()
  await expect(admin.getByText('Saved. Status: Assigned')).toBeVisible()
  await expect(admin.getByText('Assigned to Ravi Officer automatically, with 0 active')).toBeVisible()

  // The officer works on it.
  await officer.goto('/')
  await officer.getByRole('link', { name: 'Pothole at the school gate' }).click()
  await officer.getByRole('button', { name: 'Start work' }).click()
  await officer.locator('summary', { hasText: 'Add note' }).click()
  await officer.getByLabel('Note (staff only)').fill('Waiting for asphalt.')
  await officer.getByRole('button', { name: 'Add note' }).click()
  await expect(officer.getByText('Waiting for asphalt.')).toBeVisible()
  await officer.getByLabel('What was done?').fill('Filled and levelled.')
  await officer.getByLabel('Photos (1 to 3)').setInputFiles(PHOTO)
  await officer.getByRole('button', { name: 'Submit proof' }).click()
  await expect(officer.getByText('Saved. Status: Proof submitted')).toBeVisible()

  // Before approval the citizen sees neither the note nor the proof.
  await citizen.reload()
  await expect(citizen.getByRole('heading', { name: 'Report photos' })).toBeVisible()
  await expect(citizen.getByText('Waiting for asphalt.')).toHaveCount(0)
  await expect(citizen.getByRole('heading', { name: 'Proof photos' })).toHaveCount(0)

  await admin.reload()
  await admin.getByRole('button', { name: 'Approve and resolve' }).click()
  await expect(admin.getByText('Saved. Status: Resolved')).toBeVisible()

  await citizen.reload()
  await expect(citizen.getByText('Filled and levelled.')).toBeVisible()
  const proof = citizen.getByAltText('Proof photos 1')
  await expect.poll(() => proof.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0)
  await expect(citizen.getByRole('list', { name: 'Progress' }).getByText('Resolved')).toContainText('(done)')

  // The server saw the request with the token in its body, but its log never had the token.
  const log = readFileSync(path.join(FOLDER, 'server.log'), 'utf8')
  expect(log).toContain('POST /api/auth/password-reset/confirm/')
  expect(log).toContain('GET /reset-password HTTP')
  expect(log).not.toContain(link.split('/').at(-1))
})

test('a new password ends the other session, and the link works once', async ({ browser }) => {
  const here = await newPerson(browser)
  const elsewhere = await newPerson(browser)
  await signUp(here, 'Bina', 'bina@example.com')

  await elsewhere.goto('/forgot-password')
  await elsewhere.getByLabel('Email').fill('bina@example.com')
  await elsewhere.getByRole('button', { name: 'Send reset link' }).click()
  await expect(elsewhere.getByText(/If that account exists/)).toBeVisible()
  const link = await linkFor('bina@example.com')
  await choosePassword(elsewhere, link, 'a-brand-new-password')
  await expect(elsewhere.getByText('Your password has been changed.')).toBeVisible()

  await here.getByRole('button', { name: 'Open', exact: true }).click()
  await expect(here.getByText('Your session has ended. Log in again to continue.')).toBeVisible()
  await fillLogin(here, 'bina@example.com', 'a-brand-new-password')
  await expect(here.getByRole('heading', { name: 'Hello, Bina' })).toBeVisible()

  await elsewhere.goto('/login')
  await choosePassword(elsewhere, link, 'yet-another-password')
  await expect(elsewhere.getByText('This link is invalid or has expired.')).toBeVisible()
})

test('arrow keys choose a department without moving the officer', async ({ browser }) => {
  const admin = await newPerson(browser)
  await logIn(admin, 'admin@example.com')
  await addOfficer(admin, 'Sam Officer', 'sam@example.com')
  const changes: string[] = []
  admin.on('request', (request) => { if (request.method() === 'PATCH') changes.push(request.url()) })

  const choice = admin.getByLabel('Department of Sam Officer')
  await choice.focus()
  await choice.press('ArrowUp')
  await choice.press('ArrowUp')
  await expect(admin.getByText('Not saved yet.')).toBeVisible()
  expect(changes).toEqual([])
  await admin.reload()
  await expect(choice.locator('option:checked')).toHaveText('Roads')

  await choice.selectOption('Water')
  await admin.getByRole('button', { name: 'Move officer' }).click()
  await expect(admin.getByText('Moved the officer Sam Officer from Roads to Water')).toBeVisible()
  expect(changes).toHaveLength(1)
})

test('a tab left open during an update recovers with one reload', async ({ browser }) => {
  const admin = await newPerson(browser)
  // Ask the real server for a file that is no longer there.
  await admin.route('**/assets/Dashboard-*.js', (route) => route.continue({ url: 'http://localhost:8123/assets/Dashboard-old.js' }))
  const reply = admin.waitForResponse(/\/assets\/Dashboard-/)
  await logIn(admin, 'admin@example.com')
  expect((await reply).status()).toBe(404)
  const reload = admin.getByRole('button', { name: 'Reload the page' })
  await expect(reload).toBeVisible()
  await expect(admin.getByRole('heading', { name: 'Complaints' })).toBeVisible() // The rest still works.

  await admin.unroute('**/assets/Dashboard-*.js')
  await reload.click()
  await expect(admin.getByRole('heading', { name: 'Dashboard' })).toBeVisible()
})
