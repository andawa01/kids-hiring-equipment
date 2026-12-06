// Auth store — admin session state.
// Managed by Zustand; persisted to localStorage across refreshes.
// See BUILD_PLAN.md §0.7 for the full design.

export interface AuthState {
  /** 'logged-in' | 'logging-in' | 'logged-out' */
  status: 'logged-in' | 'logging-in' | 'logged-out'
  /** Admin email when logged in */
  email: string | null
  /** CSRF token from the login response */
  csrfToken: string | null
  /** Sets the session to logged-in with the given email and csrf token */
  login: (email: string, csrfToken: string) => void
  /** Sets the session to logged-out */
  logout: () => void
}
