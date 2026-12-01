import { useEffect, useState } from 'react'

import { api } from '../../api/client'


export default function AdminVerificationDashboard() {
  const [requests, setRequests] = useState([])
  const [error, setError] = useState('')
  const [notes, setNotes] = useState({})

  function load() {
    api.get('/admin/alumni-verifications').then(setRequests).catch((requestError) => {
      setError(requestError.message)
    })
  }

  useEffect(load, [])

  async function decide(requestId, decision) {
    setError('')
    try {
      await api.post(`/admin/alumni-verifications/${requestId}/decision`, {
        decision,
        notes: notes[requestId] || '',
      })
      load()
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  return (
    <section className="panel">
      <p className="eyebrow">Administrator</p>
      <h1>Alumni verification reviews</h1>
      <p>Evidence is user-supplied and unscanned. Open only fictional or fully redacted classroom files.</p>
      {error && <p role="alert" className="error">{error}</p>}
      {!requests.length && <p>No verification requests.</p>}
      <div className="review-list">
        {requests.map((request) => (
          <article className="review-card" key={request.id}>
            <h2>{request.display_name}</h2>
            <p>{request.email}</p>
            <p>Status: <span className="badge">{request.status}</span></p>
            <p>Scan status: {request.scan_status}</p>
            {request.status === 'pending' && (
              <>
                <a href={`/api/admin/alumni-verifications/${request.id}/evidence`} target="_blank" rel="noreferrer">
                  Download quarantined evidence
                </a>
                <label htmlFor={`notes-${request.id}`}>Review notes</label>
                <textarea id={`notes-${request.id}`} maxLength="500"
                  value={notes[request.id] || ''}
                  onChange={(event) => setNotes({ ...notes, [request.id]: event.target.value })} />
                <div className="actions">
                  <button onClick={() => decide(request.id, 'approved')}>Approve</button>
                  <button className="danger" onClick={() => decide(request.id, 'rejected')}>Reject</button>
                </div>
              </>
            )}
          </article>
        ))}
      </div>
    </section>
  )
}
