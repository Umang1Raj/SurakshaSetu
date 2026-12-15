import {
  ArrowUpRight,
  BriefcaseBusiness,
  Building2,
  Check,
  GraduationCap,
  HeartPulse,
  Leaf,
  PiggyBank,
  Sprout,
  UsersRound,
  Utensils,
  Wallet,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { SchemeCategory } from '../../types/schemes'

export interface CategoryOption {
  key: string
  icon: LucideIcon
  color: string
  values: SchemeCategory[]
}

export const CATEGORY_OPTIONS: CategoryOption[] = [
  { key: 'education', icon: GraduationCap, color: 'saffron', values: ['education'] },
  { key: 'agriculture', icon: Leaf, color: 'green', values: ['agriculture'] },
  { key: 'employment', icon: BriefcaseBusiness, color: 'blue', values: ['employment'] },
  { key: 'healthcare', icon: HeartPulse, color: 'rose', values: ['health'] },
  { key: 'foodSecurity', icon: Utensils, color: 'amber', values: ['food_security'] },
  { key: 'pension', icon: PiggyBank, color: 'violet', values: ['pension'] },
  { key: 'women', icon: UsersRound, color: 'pink', values: ['women_and_child'] },
  { key: 'housing', icon: Building2, color: 'teal', values: ['housing'] },
  { key: 'financial', icon: Wallet, color: 'gold', values: ['financial_inclusion'] },
  { key: 'entrepreneurship', icon: Sprout, color: 'lime', values: ['entrepreneurship', 'skill_development'] },
]

interface CategoryGridProps {
  onSelect: (categories: SchemeCategory[], categoryKey?: string) => void
  onClear?: () => void
  selectedKey?: string | null
  counts?: Record<string, number>
  disabled?: boolean
}

export function CategoryGrid({ onSelect, onClear, selectedKey = null, counts, disabled = false }: CategoryGridProps) {
  const { t } = useTranslation()
  const activeOption = CATEGORY_OPTIONS.find((item) => item.key === selectedKey) ?? null

  return (
    <div className="category-section-wrap">
      {activeOption && (
        <div className="category-active-bar" role="status">
          <span>
            {t('categories.activeFilterLabel')}: <strong>{t(`categories.${activeOption.key}Label`)}</strong>
          </span>
          {onClear && (
            <button type="button" className="filter-clear-btn" onClick={onClear} disabled={disabled}>
              <X size={14} aria-hidden="true" /> {t('categories.clearFilter')}
            </button>
          )}
        </div>
      )}
      <div className="category-grid">
        {CATEGORY_OPTIONS.map(({ key, icon: Icon, color, values }) => {
          const label = t(`categories.${key}Label`)
          const detail = t(`categories.${key}Detail`)
          const isSelected = selectedKey === key
          return (
            <button
              className={`category-card${isSelected ? ' category-card--selected' : ''}`}
              type="button"
              key={key}
              onClick={() => (isSelected && onClear ? onClear() : onSelect(values, key))}
              disabled={disabled}
              aria-pressed={isSelected}
              aria-label={t('categories.browseAria', { category: label })}
            >
              <span className={`category-icon category-icon--${color}`}>
                <Icon size={20} strokeWidth={1.9} aria-hidden="true" />
              </span>
              <span className="category-copy">
                <strong>{label}</strong>
                <small>{detail}</small>
                {counts && typeof counts[key] === 'number' && (
                  <span className="category-count">
                    {counts[key]} {counts[key] === 1 ? t('schemes.countOne') : t('schemes.countMany')}
                  </span>
                )}
              </span>
              {isSelected ? (
                <span className="category-selected-badge" aria-hidden="true">
                  <Check size={14} />
                </span>
              ) : (
                <ArrowUpRight className="category-arrow" size={16} aria-hidden="true" />
              )}
            </button>
          )
        })}
      </div>
    </div>
  )
}
