import type { Status } from './api'

export const statusNames: Record<Status, string> = {
  SUBMITTED: 'Submitted',
  UNDER_REVIEW: 'Under review',
  VERIFIED: 'Verified',
  REJECTED: 'Rejected',
  ASSIGNED: 'Assigned',
  IN_PROGRESS: 'In progress',
  RESOLUTION_SUBMITTED: 'Proof submitted',
  RESOLVED: 'Resolved',
}

const indiaTime = new Intl.DateTimeFormat('en-IN', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'Asia/Kolkata',
})

export const showTime = (value: string) => indiaTime.format(new Date(value))
