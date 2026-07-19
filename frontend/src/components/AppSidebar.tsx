import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useAuthStore } from '../store/authStore'
import { getPendingInvites } from '../services/api'
import Logo from './Logo'

interface SidebarProps {
  open: boolean
  onClose: () => void
}

function Icon({ path, path2 }: { path: string; path2?: string }) {
  return (
    <svg className="w-4 h-4 shrink-0" fill="none" stroke="currentColor" strokeWidth={1.75} viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" d={path} />
      {path2 && <path strokeLinecap="round" strokeLinejoin="round" d={path2} />}
    </svg>
  )
}

const ICONS = {
  home:      'M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z',
  home2:     'M9 22V12h6v10',
  document:  'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z',
  clipboard: 'M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2',
  users:     'M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z',
  chat:      'M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z',
  tax:       'M9 14l2 2 4-4M7 4H5a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2V6a2 2 0 00-2-2h-2',
  tax2:      'M9 14l2 2 4-4',
  user:      'M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z',
  mizan:     'M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z',
}

const FREELANCER_NAV = [
  { to: '/dashboard',  icon: 'home',     icon2: 'home2',  label: 'Ana Sayfa'    },
  { to: '/documents',  icon: 'document', icon2: undefined, label: 'Belgelerim'  },
  { to: '/messages',   icon: 'chat',     icon2: undefined, label: 'Mesajlar'    },
  { to: '/tax',        icon: 'tax',      icon2: undefined, label: 'Vergi Özeti' },
  { to: '/profile',    icon: 'user',     icon2: undefined, label: 'Profilim'    },
]

const ACCOUNTANT_NAV = [
  { to: '/accountant/home',    icon: 'home',      icon2: 'home2',  label: 'Ana Sayfa',     badge: false },
  { to: '/accountant',         icon: 'clipboard', icon2: undefined, label: 'Belge Paneli', badge: false },
  { to: '/accountant/clients', icon: 'users',     icon2: undefined, label: 'Müşterilerim', badge: true  },
  { to: '/messages',           icon: 'chat',      icon2: undefined, label: 'Mesajlar',     badge: false },
  { to: '/tax',                icon: 'tax',       icon2: undefined, label: 'Vergi Özeti',  badge: false },
  { to: '/mizan',              icon: 'mizan',     icon2: undefined, label: 'Mizan',        badge: false },
  { to: '/profile',            icon: 'user',      icon2: undefined, label: 'Profilim',     badge: false },
]

export default function AppSidebar({ open, onClose }: SidebarProps) {
  const { user, logout } = useAuthStore()
  const nav = user?.role === 'accountant' ? ACCOUNTANT_NAV : FREELANCER_NAV
  const [pendingCount, setPendingCount] = useState(0)

  useEffect(() => {
    if (user?.role !== 'accountant') return
    const fetch = () => getPendingInvites().then((r) => setPendingCount(r.data.length)).catch(() => {})
    fetch()
    const iv = setInterval(fetch, 30000)
    return () => clearInterval(iv)
  }, [user?.role])

  return (
    <aside className={`fixed top-0 left-0 h-full w-60 bg-white border-r border-zinc-200 z-40 flex flex-col shadow-xl transition-transform duration-200 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
      <div className="flex items-center justify-between px-4 py-4 border-b border-zinc-100">
        <Logo />
        <button onClick={onClose} className="text-zinc-400 hover:text-zinc-600 p-1 rounded hover:bg-zinc-100">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <nav className="flex-1 px-2 py-3 space-y-0.5 overflow-y-auto">
        {nav.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to.endsWith('/home') || item.to === '/accountant'}
            onClick={onClose}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-zinc-900 text-white'
                  : 'text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900'
              }`
            }
          >
            <Icon path={ICONS[item.icon as keyof typeof ICONS]} path2={item.icon2 ? ICONS[item.icon2 as keyof typeof ICONS] : undefined} />
            <span className="flex-1">{item.label}</span>
            {item.badge && pendingCount > 0 && (
              <span className="bg-red-500 text-white text-[11px] font-bold px-1.5 py-0.5 rounded-full min-w-[18px] text-center leading-none">
                {pendingCount > 99 ? '99+' : pendingCount}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-zinc-100 px-4 py-4">
        <p className="text-sm font-medium text-zinc-800 truncate">{user?.full_name || user?.email}</p>
        <p className="text-xs text-zinc-400 truncate mt-0.5">{user?.role === 'accountant' ? 'Muhasebeci' : 'Freelancer'}</p>
        <button onClick={logout} className="mt-3 text-xs text-zinc-400 hover:text-red-500 transition-colors">
          Çıkış Yap
        </button>
      </div>
    </aside>
  )
}
