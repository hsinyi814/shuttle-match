import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export interface NavItem {
  key: string // 路徑
  label: string
  icon: ReactNode
}

/** 下方導覽列（手機優先）。樣式在 index.css 的 .bottom-nav。 */
export function BottomNav({ items, selected }: { items: NavItem[]; selected?: string }) {
  return (
    <nav className="bottom-nav" aria-label="主要導覽">
      {items.map((i) => (
        <Link
          key={i.key}
          to={i.key}
          className={`bottom-nav__item${i.key === selected ? ' is-active' : ''}`}
          aria-current={i.key === selected ? 'page' : undefined}
        >
          {i.icon}
          <span>{i.label}</span>
        </Link>
      ))}
    </nav>
  )
}
