import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, Bot, Zap, Link2, AlertTriangle, Network,
} from 'lucide-react'

const coreItems = [
  { to: '/',         label: 'Dashboard',        icon: LayoutDashboard },
  { to: '/design',   label: 'Design Analysis',  icon: Bot },
  { to: '/failures', label: 'Failure Records',  icon: AlertTriangle },
]

const aiItems = [
  { to: '/impact',    label: 'Change Impact',    icon: Zap },
  { to: '/cofailure', label: 'Co-Failure',       icon: Link2 },
  { to: '/graph',     label: 'Knowledge Graph',  icon: Network },
]

function NavItem({ to, label, icon: Icon }) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      className={({ isActive }) =>
        [
          'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors',
          isActive
            ? 'bg-aeon-primary text-white'
            : 'text-slate-400 hover:text-white hover:bg-white/5',
        ].join(' ')
      }
    >
      <Icon size={18} />
      {label}
    </NavLink>
  )
}

function SectionLabel({ children }) {
  return (
    <p className="px-3 pt-4 pb-1 text-xs font-semibold uppercase tracking-wider text-slate-600">
      {children}
    </p>
  )
}

export default function Sidebar() {
  return (
    <aside className="w-64 bg-aeon-surface border-r border-aeon-border flex flex-col shrink-0">
      {/* Logo */}
      <div className="px-6 py-5 border-b border-aeon-border">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-aeon-primary flex items-center justify-center">
            <span className="text-white font-bold text-sm">A</span>
          </div>
          <div>
            <h1 className="text-white font-bold text-lg leading-none">Aeon</h1>
            <p className="text-slate-400 text-xs">Design Intelligence</p>
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-3 overflow-y-auto">
        <SectionLabel>Engineering</SectionLabel>
        <div className="space-y-0.5">
          {coreItems.map(item => <NavItem key={item.to} {...item} />)}
        </div>

        <div className="mt-3 border-t border-aeon-border/50 pt-1">
          <SectionLabel>AI Intelligence</SectionLabel>
          <div className="space-y-0.5">
            {aiItems.map(item => <NavItem key={item.to} {...item} />)}
          </div>
        </div>
      </nav>

      {/* Footer */}
      <div className="px-6 py-4 border-t border-aeon-border">
        <p className="text-slate-500 text-xs">Predictive intelligence at the design stage</p>
      </div>
    </aside>
  )
}
