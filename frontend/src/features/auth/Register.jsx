import { useState } from 'react'

import { api } from '../../api/client'
import EmailVerification from './EmailVerification'


const initialForm = {
  displayName: '',
  email: '',
  password: '',
  confirmPassword: '',
  affiliation: 'student',
}

export default function Register() {
  const [form, setForm] = useState(initialForm)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [registered, setRegistered] = useState(null)

  function updateField(event) {
    setForm((current) => ({
      ...current,
      [event.target.name]: event.target.value,
    }))
  }

  function validate() {
    if (
      form.affiliation === 'student'
      && !form.email.toLowerCase().endsWith('@ufl.edu')
    ) {
      return 'Students must use an @ufl.edu email address.'
    }
    if (form.password.length < 12) return 'Password must be at least 12 characters.'
    if (form.password !== form.confirmPassword) return 'Passwords do not match.'
    return ''
  }

  async function handleSubmit(event) {
    event.preventDefault()
    const validationError = validate()
    if (validationError) {
      setError(validationError)
      return
    }

    setError('')
    setLoading(true)
    try {
      const result = await api.post('/auth/register', {
        display_name: form.displayName,
        email: form.email,
        password: form.password,
        affiliation: form.affiliation,
      })
      setRegistered(result.user)
    } catch (requestError) {
      setError(requestError.message || 'Unable to create the account.')
    } finally {
      setLoading(false)
    }
  }

  if (registered) {
    return (
      <EmailVerification
        email={registered.email}
        affiliation={registered.affiliation}
      />
    )
  }

  return (
    <main>
      <section className="panel auth-panel">
        <p className="eyebrow">Join SwampSpace</p>
        <h1>Create an account</h1>
        <p>Choose the registration path that matches your UF connection.</p>
        <form onSubmit={handleSubmit}>
          <label htmlFor="register-affiliation">I am a</label>
          <select
            id="register-affiliation"
            name="affiliation"
            value={form.affiliation}
            onChange={updateField}
          >
            <option value="student">Current student</option>
            <option value="alumni">UF alumnus/alumna</option>
          </select>

          <label htmlFor="register-name">Display name</label>
          <input id="register-name" name="displayName" type="text"
            autoComplete="name" minLength="2" maxLength="100"
            value={form.displayName} onChange={updateField} required />

          <label htmlFor="register-email">
            {form.affiliation === 'student' ? 'UF email' : 'Email'}
          </label>
          <input id="register-email" name="email" type="email"
            autoComplete="email" value={form.email} onChange={updateField} required />
          <p className="hint">
            {form.affiliation === 'student'
              ? 'Students must use an @ufl.edu address.'
              : 'Alumni may use any valid email, then submit fictional or fully redacted PDF evidence.'}
          </p>

          <label htmlFor="register-password">Password</label>
          <input id="register-password" name="password" type="password"
            autoComplete="new-password" minLength="12" maxLength="128"
            value={form.password} onChange={updateField} required />

          <label htmlFor="register-confirm-password">Confirm password</label>
          <input id="register-confirm-password" name="confirmPassword" type="password"
            autoComplete="new-password" value={form.confirmPassword}
            onChange={updateField} required />

          {error && <p role="alert" className="error">{error}</p>}
          <div className="actions">
            <button type="submit" disabled={loading}>
              {loading ? 'Creating account…' : 'Register'}
            </button>
            <a href="/">Back to login</a>
          </div>
        </form>
      </section>
    </main>
  )
}
