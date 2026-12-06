import React, { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useLogin, useMe } from '@/lib/adminApi'
import { useAuth } from '@/stores/auth'
import { isApiError } from '@/lib/errors'
import { Button, ErrorNote, Field, Input } from '@/components/admin/ui'

export default function AdminLogin() {
  const navigate = useNavigate()
  const me = useMe()
  const login = useLogin()
  const setSession = useAuth((s) => s.login)
  const setLoggingIn = useAuth((s) => s.setLoggingIn)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [needsOtp, setNeedsOtp] = useState(false)
  const [error, setError] = useState('')

  // Already signed in (cookie still valid) — skip the form.
  if (me.isSuccess) return <Navigate to="/admin" replace />

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoggingIn()
    login.mutate(
      { email: email.trim(), password, ...(needsOtp || otp ? { otp: otp.trim() } : {}) },
      {
        onSuccess: (data) => {
          setSession(email.trim(), data.csrf_token)
          navigate('/admin', { replace: true })
        },
        onError: (err) => {
          if (isApiError(err) && err.code === 'otp_required') {
            setNeedsOtp(true)
            setError('Enter the 6-digit code from your authenticator app.')
          } else if (isApiError(err) && err.code === 'invalid_otp') {
            setNeedsOtp(true)
            setError('That code is not right. Try again.')
          } else {
            setError(isApiError(err) ? err.detail : 'Could not sign in. Please try again.')
          }
        },
      }
    )
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-50 px-4">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <p className="text-2xl font-bold text-indigo-700">PartyPlay</p>
          <p className="text-xs font-medium uppercase tracking-widest text-gray-500">Admin panel</p>
        </div>
        <form onSubmit={submit} className="space-y-4 rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
          <div>
            <h1 className="text-lg font-semibold text-gray-900">Sign in</h1>
            <p className="mt-1 text-sm text-gray-500">Use your admin email and password.</p>
          </div>

          {error && <ErrorNote message={error} />}

          <Field label="Email">
            <Input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="owner@example.com"
            />
          </Field>

          <Field label="Password">
            <Input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </Field>

          {needsOtp && (
            <Field label="Authenticator code" hint="6 digits from your authenticator app.">
              <Input
                inputMode="numeric"
                autoComplete="one-time-code"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                placeholder="123456"
                maxLength={10}
              />
            </Field>
          )}

          <Button type="submit" className="w-full" disabled={login.isPending}>
            {login.isPending ? 'Signing in…' : 'Sign in'}
          </Button>
        </form>
        <p className="mt-4 text-center text-xs text-gray-400">
          The session is stored in a secure HttpOnly cookie.
        </p>
      </div>
    </div>
  )
}
