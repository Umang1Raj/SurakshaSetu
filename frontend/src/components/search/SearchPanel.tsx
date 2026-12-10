import { ArrowRight, Search, SlidersHorizontal } from 'lucide-react'
import { useState, type FormEvent } from 'react'

export function SearchPanel() {
  const [query, setQuery] = useState('')
  const [message, setMessage] = useState('')

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMessage(query.trim()
      ? 'Scheme search is being prepared. Results will appear here when the catalog service is available.'
      : 'Enter a goal or need to prepare your search.')
  }

  return (
    <section className="search-card" aria-labelledby="search-title">
      <div className="search-card-heading">
        <div><span className="eyebrow">START WITH WHAT YOU NEED</span><h2 id="search-title">What are you looking for?</h2></div>
        <span className="search-index">01 <span>/ 03</span></span>
      </div>
      <form className="search-form" onSubmit={submitSearch}>
        <label className="sr-only" htmlFor="benefit-search">Describe what kind of support you are looking for</label>
        <Search aria-hidden="true" className="search-icon" size={20} />
        <input
          id="benefit-search"
          value={query}
          onChange={(event) => { setQuery(event.target.value); setMessage('') }}
          placeholder="e.g. support for my child’s education"
        />
        <button className="search-submit" type="submit">Explore <ArrowRight size={17} /></button>
      </form>
      <div className="search-footnote">
        <span><SlidersHorizontal size={14} /> You can browse by category below</span>
        <span className="not-live-label"><span /> Search results not yet available</span>
      </div>
      {message && <p className="form-message" role="status" aria-label="Search message">{message}</p>}
    </section>
  )
}
