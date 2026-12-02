import { useEffect, useState } from 'react'
import { api } from '../../api/client'

export default function JobBoard() {
    // Store job listings and current filter selections
    const [jobs, setJobs] = useState([])
    const [search, setSearch] = useState('')
    const [employmentType, setEmploymentType] = useState('')
    const [workArrangement, setWorkArrangement] = useState('')
    const [field, setField] = useState('')
    // Track loading and API errors
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')

    // Reload listings whenever a search or filter changes
    useEffect(() => {
        async function loadJobs() {
            setLoading(true)
            setError('')

            try {
                // Build query parameters from selected filters
                const params = new URLSearchParams()
                if (search.trim()) params.set('search', search.trim())
                if (employmentType) params.set('employment_type', employmentType)
                if (workArrangement) params.set('work_arrangement', workArrangement)
                if (field) params.set('field', field)

                // Request matching listings from backend
                const query = params.toString()
                const data = await api.get(`/community/jobs${query ? `?${query}` : ''}`)
                setJobs(data)
            } catch (requestError) {
                setError(requestError.message || 'Unable to load job listings.')
            } finally {
                setLoading(false)
            }
        }

        loadJobs()
    }, [search, employmentType, workArrangement, field])

    return (
        <section className="panel">
            <h1>Jobs & Internships</h1>
            <p>Explore opportunities for the UF community.</p>

            {/* Search and filter controls. */}
            <div className="job-filters">
                <input
                    type="search"
                    placeholder="Search jobs..."
                    value={search}
                    onChange={event => setSearch(event.target.value)}
                />

                <select value={employmentType} onChange={event => setEmploymentType(event.target.value)}>
                    <option value="">All employment types</option>
                    <option value="full-time">Full-time</option>
                    <option value="part-time">Part-time</option>
                    <option value="internship">Internship</option>
                    <option value="contract">Contract</option>
                </select>

                <select value={workArrangement} onChange={event => setWorkArrangement(event.target.value)}>
                    <option value="">All work arrangements</option>
                    <option value="remote">Remote</option>
                    <option value="hybrid">Hybrid</option>
                    <option value="on-site">On-site</option>
                </select>

                <select value={field} onChange={event => setField(event.target.value)}>
                    <option value="">All fields</option>
                    <option value="technology">Technology</option>
                    <option value="engineering">Engineering</option>
                    <option value="business">Business</option>
                </select>
            </div>

            {/* Display loading, error, and empty-result messages*/}
            {loading && <p>Loading jobs...</p>}
            {error && <p className="error" role="alert">{error}</p>}

            {!loading && !error && jobs.length === 0 && (
                <p className="hint">No matching opportunities found.</p>
            )}

            {/* Display each listing and its application link. */}
            {jobs.map(job => (
                <article className="community-post" key={job.id}>
                    <h2>{job.title}</h2>
                    <h3>{job.company}</h3>
                    <p className="hint">
                        {job.employment_type} · {job.work_arrangement} · {job.field}
                    </p>
                    <p>{job.location}</p>
                    <p>{job.description}</p>
                    <a href={job.application_url} target="_blank" rel="noopener noreferrer">
                        Apply
                    </a>
                </article>
            ))}
        </section>
    )
}