import { ArrowRight, Search, SlidersHorizontal } from 'lucide-react'
import { type FormEvent } from 'react'

interface SearchPanelProps {
  query: string
  loading: boolean
  error: string | null
  onQueryChange: (query: string) => void
  onSearch: (query: string) => void
}

export function SearchPanel({ query, loading, error, onQueryChange, onSearch }: SearchPanelProps) {
  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!loading) onSearch(query.trim())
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
          onChange={(event) => onQueryChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }
          }}
          placeholder="e.g. support for my child’s education"
        />
        <button className="search-submit" type="submit" disabled={loading}>
          {loading ? 'Searching…' : 'Explore'} <ArrowRight size={17} />
        </button>
      </form>
      <div className="search-footnote">
        <span><SlidersHorizontal size={14} /> Search or browse the scheme catalog</span>
        <span className="search-privacy-note">Use general terms; no personal details needed</span>
      </div>
      {loading && <p className="form-message" role="status">Searching the scheme catalog…</p>}
      {error && <p className="discovery-error" role="alert">{error}</p>}
    </section>
  )
}
