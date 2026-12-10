import { ArrowUpRight, BriefcaseBusiness, Building2, GraduationCap, HeartPulse, Leaf, PiggyBank, Sprout, Wallet, UsersRound } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

interface Category { label: string; detail: string; icon: LucideIcon; color: string }

const categories: Category[] = [
  { label: 'Education', detail: 'Learning & scholarships', icon: GraduationCap, color: 'saffron' },
  { label: 'Agriculture', detail: 'Farming & rural support', icon: Leaf, color: 'green' },
  { label: 'Employment', detail: 'Jobs & livelihoods', icon: BriefcaseBusiness, color: 'blue' },
  { label: 'Healthcare', detail: 'Health & wellbeing', icon: HeartPulse, color: 'rose' },
  { label: 'Pension', detail: 'Support through life', icon: PiggyBank, color: 'violet' },
  { label: 'Women empowerment', detail: 'Opportunity & support', icon: UsersRound, color: 'pink' },
  { label: 'Housing', detail: 'A place to call home', icon: Building2, color: 'teal' },
  { label: 'Financial inclusion', detail: 'Banking & security', icon: Wallet, color: 'gold' },
  { label: 'Entrepreneurship & skills', detail: 'Build your next step', icon: Sprout, color: 'lime' },
]

export function CategoryGrid() {
  return (
    <div className="category-grid">
      {categories.map(({ label, detail, icon: Icon, color }) => (
        <a className="category-card" href="#discover" key={label} aria-label={`${label}: browse category (scheme search not yet available)`}>
          <span className={`category-icon category-icon--${color}`}><Icon size={20} strokeWidth={1.8} /></span>
          <span className="category-copy"><strong>{label}</strong><small>{detail}</small></span>
          <ArrowUpRight className="category-arrow" size={16} />
        </a>
      ))}
    </div>
  )
}
