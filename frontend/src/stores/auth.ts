// Admin session state. The session itself lives in an HttpOnly cookie set by the
// backend; this store only remembers who we are and the CSRF token for writes.
// `api/client.ts` reads the readable `pp_csrf` cookie directly, so a refresh works
// even before this store rehydrates.

import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export interface AuthState {
  /** 'logged-in' | 'logging-in' | 'logged-out' */
  status: 'logged-in' | 'logging-in' | 'logged-out'
  /** Admin email when logged in */
  email: string | null
  /** CSRF token from the login response */
  csrfToken: string | null
  /** Sets the session to logged-in with the given email and csrf token */
  login: (email: string, csrfToken: string) => void
  /** Sets the session to logging-in (used while the login request is in flight) */
  setLoggingIn: () => void
  /** Sets the session to logged-out */
  logout: () => void
}

export const useAuth = create<AuthState>()(
  persist(
    (set) => ({
      status: 'logged-out',
      email: null,
      csrfToken: null,
      login: (email, csrfToken) => set({ status: 'logged-in', email, csrfToken }),
      setLoggingIn: () => set({ status: 'logging-in' }),
      logout: () => set({ status: 'logged-out', email: null, csrfToken: null }),
    }),
    {
      name: 'pp_admin_auth',
      partialize: (s) => ({ email: s.email, csrfToken: s.csrfToken }),
      onRehydrateStorage: () => (state) => {
        // We cannot trust a stored "logged-in" after the cookie expires; the
        // AdminLayout verifies the real session with GET /auth/me on mount.
        if (state && state.email) state.status = 'logged-in'
      },
    }
  )
)
