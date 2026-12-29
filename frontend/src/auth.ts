import { createContext, useContext } from 'react'

import type { User } from './api'

type Auth = {
  user: User | null
  /** The session ended by itself, so the login page explains why it is shown. */
  expired: boolean
  setUser: (user: User | null) => void
  /** Ask the server who is signed in now. */
  refresh: () => Promise<void>
}

export const AuthContext = createContext<Auth>({
  user: null, expired: false, setUser: () => {}, refresh: async () => {},
})

export const useAuth = () => useContext(AuthContext)
