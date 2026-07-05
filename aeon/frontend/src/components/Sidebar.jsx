import { NavLink } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { getFeedStatus } from '../lib/api.js'
import {
  LayoutDashboard, Bot, Zap, Link2, AlertTriangle, Network, ClipboardList, PlugZap,
  ExternalLink, Circle, Ticket,
} from 'lucide-react'

const PMS_URL = 'http://localhost:8000/pms'

const sections = [
  {
    label: 'Overview',
    items: [
      { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    ],
  },
  {
    label: 'Ingestion',
    items: [
      { to: '/sources', label: 'Data Sources', icon: PlugZap },
      { external: true, href: PMS_URL, label: 'PMS Console', icon: Ticket },
    ],
  },
  {
    label: 'Engineering',
    items: [
      { to: '/design',   label: 'Design Analysis',  icon: Bot },
      { to: '/register', label: 'Risk Register',    icon: ClipboardList },
      { to: '/failures', label: 'Failure Records',  icon: AlertTriangle },
    ],
  },
  {
    label: 'AI Intelligence',
    items: [
      { to: '/impact',    label: 'Change Impact',    icon: Zap },
      { to: '/cofailure', label: 'Co-Failure',       icon: Link2 },
      { to: '/graph',     label: 'Knowledge Graph',  icon: Network },
    ],
  },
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

function ExternalItem({ href, label, icon: Icon, online }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title="External application (opens in a new tab)"
      className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium text-slate-400 hover:text-white hover:bg-white/5 transition-colors"
    >
      <Icon size={18} />
      <span>{label}</span>
      <ExternalLink size={11} className="ml-auto text-slate-600" />
      {online !== null && (
        <Circle
          size={6}
          className={online ? 'text-green-400 fill-green-400' : 'text-slate-600 fill-slate-600'}
        />
      )}
    </a>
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
  const [pmsOnline, setPmsOnline] = useState(null)

  useEffect(() => {
    // PMS console is served by the backend, so backend reachability = console up
    getFeedStatus()
      .then(() => setPmsOnline(true))
      .catch(() => setPmsOnline(false))
  }, [])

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
        {sections.map((section, i) => (
          <div key={section.label} className={i > 0 ? 'mt-3 border-t border-aeon-border/50 pt-1' : ''}>
            <SectionLabel>{section.label}</SectionLabel>
            <div className="space-y-0.5">
              {section.items.map(item =>
                item.external
                  ? <ExternalItem key={item.href} {...item} online={pmsOnline} />
                  : <NavItem key={item.to} {...item} />
              )}
            </div>
          </div>
        ))}
      </nav>

      {/* Footer */}
      <div className="px-6 py-4 border-t border-aeon-border">
        <p className="text-slate-500 text-xs">Predictive intelligence at the design stage</p>
      </div>
    </aside>
  )
}
