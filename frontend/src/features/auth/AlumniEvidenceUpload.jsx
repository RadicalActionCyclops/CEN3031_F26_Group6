import { useState } from 'react'

import { api } from '../../api/client'


export default function AlumniEvidenceUpload({ onSubmitted }) {
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(event) {
    event.preventDefault()
    if (!file) return
    if (file.size > 5 * 1024 * 1024) {
      setError('PDF evidence must be 5 MB or smaller.')
      return
    }
    setError('')
    setLoading(true)
    const body = new FormData()
    body.append('evidence', file)
    try {
      const result = await api.post('/verification/alumni/evidence', body)
      onSubmitted?.(result)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={submit}>
      <h2>Submit graduation evidence</h2>
      <p>
        For classroom demonstrations, upload only a fictional or fully redacted PDF.
        Do not upload a real transcript or any document containing sensitive data.
      </p>
      <label htmlFor="alumni-evidence">PDF evidence (maximum 5 MB)</label>
      <input id="alumni-evidence" type="file" accept="application/pdf,.pdf"
        onChange={(event) => setFile(event.target.files[0] || null)} required />
      <p className="hint">Uploads are quarantined and marked unscanned until review.</p>
      {error && <p role="alert" className="error">{error}</p>}
      <button type="submit" disabled={loading || !file}>
        {loading ? 'Uploading…' : 'Submit for review'}
      </button>
    </form>
  )
}
