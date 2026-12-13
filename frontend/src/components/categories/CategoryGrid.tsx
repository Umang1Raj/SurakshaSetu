import { ArrowUpRight, BriefcaseBusiness, Building2, GraduationCap, HeartPulse, Leaf, PiggyBank, Sprout, Wallet, UsersRound } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { SchemeCategory } from '../../types/schemes'

interface Category { label: string; detail: string; icon: LucideIcon; color: string; values: SchemeCategory[] }

const categories: Category[] = [
  { label: 'Education', detail: 'Learning & scholarships', icon: GraduationCap, color: 'saffron', values: ['education'] },
  { label: 'Agriculture', detail: 'Farming & rural support', icon: Leaf, color: 'green', values: ['agriculture'] },
  { label: 'Employment', detail: 'Jobs & livelihoods', icon: BriefcaseBusiness, color: 'blue', values: ['employment'] },
  { label: 'Healthcare', detail: 'Health & wellbeing', icon: HeartPulse, color: 'rose', values: ['health'] },
  { label: 'Pension', detail: 'Support through life', icon: PiggyBank, color: 'violet', values: ['social_security'] },
  { label: 'Women empowerment', detail: 'Opportunity & support', icon: UsersRound, color: 'pink', values: ['women_and_child'] },
  { label: 'Housing', detail: 'A place to call home', icon: Building2, color: 'teal', values: ['housing'] },
  { label: 'Financial inclusion', detail: 'Banking & security', icon: Wallet, color: 'gold', values: ['financial_inclusion'] },
  { label: 'Entrepreneurship & skills', detail: 'Build your next step', icon: Sprout, color: 'lime', values: ['entrepreneurship', 'skill_development'] },
]

interface CategoryGridProps {
  onSelect: (categories: SchemeCategory[]) => void
  disabled?: boolean
}

export function CategoryGrid({ onSelect, disabled = false }: CategoryGridProps) {
  return (
    <div className="category-grid">
      {categories.map(({ label, detail, icon: Icon, color, values }) => (
        <button className="category-card" type="button" key={label} onClick={() => onSelect(values)} disabled={disabled} aria-label={`Browse ${label} schemes`}>
          <span className={`category-icon category-icon--${color}`}><Icon size={20} strokeWidth={1.8} /></span>
          <span className="category-copy"><strong>{label}</strong><small>{detail}</small></span>
          <ArrowUpRight className="category-arrow" size={16} />
        </button>
      ))}
    </div>
  )
}
