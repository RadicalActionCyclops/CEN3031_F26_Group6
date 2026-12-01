import { useState } from 'react'

import { api } from '../../api/client'


export default function EmailVerification({ email, affiliation }) {
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(false)
  const [verified, setVerified] = useState(false)

  async function verify(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    setLoading(true)
    try {
      const result = await api.post('/auth/verify-email', { email, code })
      setMessage(result.detail)
      setVerified(true)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  async function resend() {
    setError('')
    setMessage('')
    try {
      const result = await api.post('/auth/resend-verification', { email })
      setMessage(result.detail)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  if (verified) {
    return (
      <main>
        <section className="panel auth-panel">
          <h1>Email verified</h1>
          <p className="success">{message}</p>
          {affiliation === 'alumni' && (
            <p>Log in, then open Verification to submit redacted PDF evidence.</p>
          )}
          <a href="/">Continue to login</a>
        </section>
      </main>
    )
  }

  return (
    <main>
      <section className="panel auth-panel">
        <p className="eyebrow">Verify your email</p>
        <h1>Enter the six-digit code</h1>
        <p>We sent a code to <strong>{email}</strong>. It expires in 10 minutes.</p>
        <form onSubmit={verify}>
          <label htmlFor="verification-code">Verification code</label>
          <input id="verification-code" inputMode="numeric" autoComplete="one-time-code"
            pattern="[0-9]{6}" maxLength="6" value={code}
            onChange={(event) => setCode(event.target.value.replace(/\D/g, ''))}
            required />
          {error && <p role="alert" className="error">{error}</p>}
          {message && <p role="status" className="success">{message}</p>}
          <div className="actions">
            <button type="submit" disabled={loading || code.length !== 6}>
              {loading ? 'Verifying…' : 'Verify email'}
            </button>
            <button type="button" className="secondary" onClick={resend}>
              Resend code
            </button>
          </div>
        </form>
        <p className="hint">
          Student Email Verification Complete
        </p>
      </section>
    </main>
  )
}
