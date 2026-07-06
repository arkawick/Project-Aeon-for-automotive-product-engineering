import { NavLink } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { getFeedStatus, getJiraStatus } from '../lib/api.js'
import {
  LayoutDashboard, Bot, Zap, Link2, AlertTriangle, Network, ClipboardList, PlugZap,
  ExternalLink, Circle, Ticket, MessageSquare, SquareKanban,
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
      { jira: true, label: 'JIRA', icon: SquareKanban },
    ],
  },
  {
    label: 'Engineering',
    items: [
      { to: '/design',    label: 'Design Analysis',  icon: Bot },
      { to: '/assistant', label: 'Assistant',        icon: MessageSquare },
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

function JiraItem({ label, icon: Icon, status }) {
  // status: null (checking) | {status: 'live'|'mock', base_url, project_key}
  const live = status?.status === 'live'
  const dotClass =
    status === null ? 'text-slate-600 fill-slate-600'
    : live ? 'text-green-400 fill-green-400'
    : 'text-amber-400 fill-amber-400'   // mock = endpoint up, not connected to real JIRA
  const tip = status === null ? 'Checking JIRA…'
    : live ? `JIRA connected — ${status.project_key} (opens board)`
    : 'JIRA in mock mode (no credentials configured)'

  const body = (
    <>
      <Icon size={18} />
      <span>{label}</span>
      <span className="ml-auto text-xs text-slate-600 font-normal">
        {status === null ? '' : live ? 'live' : 'mock'}
      </span>
      {live && <ExternalLink size={11} className="text-slate-600" />}
      <Circle size={6} className={dotClass} />
    </>
  )
  const cls = 'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium text-slate-400 transition-colors'

  return live ? (
    <a href={status.base_url} target="_blank" rel="noopener noreferrer" title={tip}
      className={`${cls} hover:text-white hover:bg-white/5`}>
      {body}
    </a>
  ) : (
    <div title={tip} className={`${cls} cursor-default`}>{body}</div>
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
  const [jiraStatus, setJiraStatus] = useState(null)

  useEffect(() => {
    // PMS console is served by the backend, so backend reachability = console up
    getFeedStatus()
      .then(() => setPmsOnline(true))
      .catch(() => setPmsOnline(false))
    getJiraStatus()
      .then(setJiraStatus)
      .catch(() => setJiraStatus({ status: 'mock' }))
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
                item.jira
                  ? <JiraItem key="jira" {...item} status={jiraStatus} />
                  : item.external
                    ? <ExternalItem key={item.href} {...item} online={pmsOnline} />
                    : <NavItem key={item.to} {...item} />
              )}
            </div>
          </div>
        ))}
      </nav>

    </aside>
  )
}
