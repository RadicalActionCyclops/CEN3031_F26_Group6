import { useEffect, useState } from 'react'

import { api } from '../../api/client'
import AlumniEvidenceUpload from './AlumniEvidenceUpload'


export default function VerificationStatus() {
  const [status, setStatus] = useState(null)
  const [error, setError] = useState('')

  function load() {
    api.get('/verification/status').then(setStatus).catch((requestError) => {
      setError(requestError.message)
    })
  }

  useEffect(load, [])

  if (error) return <section className="panel"><p role="alert" className="error">{error}</p></section>
  if (!status) return <section className="panel"><p role="status">Loading verification status…</p></section>

  const request = status.latest_request
  const canSubmit = status.affiliation === 'alumni'
    && status.email_verified
    && (!request || request.status === 'rejected')

  return (
    <section className="panel">
      <p className="eyebrow">Account verification</p>
      <h1>Verification status</h1>
      <dl>
        <dt>Email ownership</dt><dd>{status.email_verified ? 'Verified' : 'Not verified'}</dd>
        <dt>Affiliation</dt><dd>{status.affiliation}</dd>
        <dt>Membership review</dt><dd>{status.affiliation_status}</dd>
        <dt>Account status</dt><dd>{status.account_status}</dd>
      </dl>
      {request && (
        <div className="review-status">
          <h2>Latest alumni request</h2>
          <p>Status: <span className="badge">{request.status}</span></p>
          <p>File scan: {request.scan_status}. Unscanned files are not considered safe.</p>
          {request.decision_notes && <p>Reviewer note: {request.decision_notes}</p>}
        </div>
      )}
      {canSubmit && <AlumniEvidenceUpload onSubmitted={load} />}
    </section>
  )
}
