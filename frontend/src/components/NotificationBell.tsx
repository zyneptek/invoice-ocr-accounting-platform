import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  getNotifications,
  getUnreadCount,
  markAllRead,
  markNotificationRead,
  type NotificationItem,
} from '../services/api'
import { useAuthStore } from '../store/authStore'

function TypeIcon({ type }: { type: string }) {
  const cls = 'w-4 h-4 shrink-0'
  if (type === 'new_message')
    return <svg className={cls} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" /></svg>
  if (type === 'document_approved')
    return <svg className={cls} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
  if (type === 'document_rejected')
    return <svg className={cls} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M10 14l2-2m0 0l2-2m-2 2l-2-2m2 2l2 2m7-2a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
  if (type === 'document_reuploaded')
    return <svg className={cls} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13" /></svg>
  if (type === 'document_reviewing')
    return <svg className={cls} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" /></svg>
  if (type === 'partnership_invite' || type === 'partnership_accepted')
    return <svg className={cls} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z" /></svg>
  return <svg className={cls} fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6 6 0 10-12 0v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" /></svg>
}

const TYPE_COLOR: Record<string, string> = {
  document_approved:  'text-emerald-600 bg-emerald-50',
  document_rejected:  'text-red-500 bg-red-50',
  new_message:        'text-zinc-600 bg-zinc-100',
  document_reuploaded:'text-amber-600 bg-amber-50',
  document_reviewing: 'text-blue-600 bg-blue-50',
  partnership_invite: 'text-zinc-700 bg-zinc-100',
  partnership_accepted:'text-emerald-600 bg-emerald-50',
}

export default function NotificationBell() {
  const navigate = useNavigate()
  const role = useAuthStore((s) => s.user?.role)
  const [count, setCount]   = useState(0)
  const [open, setOpen]     = useState(false)
  const [items, setItems]   = useState<NotificationItem[]>([])
  const ref = useRef<HTMLDivElement>(null)

  const fetchCount = async () => {
    try { const r = await getUnreadCount(); setCount(r.data.count) } catch { /* sessiz */ }
  }

  const fetchAll = async () => {
    try { const r = await getNotifications(); setItems(r.data) } catch { /* sessiz */ }
  }

  useEffect(() => {
    fetchCount()
    const iv = setInterval(fetchCount, 10_000)
    return () => clearInterval(iv)
  }, [])

  useEffect(() => { if (open) fetchAll() }, [open])

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const getRoute = (n: NotificationItem): string => {
    const docId = n.document_id
    if (n.type === 'new_message') {
      if (docId) return role === 'accountant' ? `/accountant?doc=${docId}` : `/documents?doc=${docId}`
      return '/messages'
    }
    if (['document_approved', 'document_rejected', 'document_reuploaded', 'document_reviewing'].includes(n.type)) {
      if (docId) return role === 'accountant' ? `/accountant?doc=${docId}` : `/documents?doc=${docId}`
      return role === 'accountant' ? '/accountant' : '/documents'
    }
    if (n.type === 'partnership_invite') return '/accountant'
    if (n.type === 'partnership_accepted') return '/dashboard'
    return '/'
  }

  const handleClick = async (n: NotificationItem) => {
    if (!n.is_read) {
      await markNotificationRead(n.id)
      setItems((prev) => prev.map((item) => item.id === n.id ? { ...item, is_read: true } : item))
      setCount((c) => Math.max(0, c - 1))
    }
    setOpen(false)
    navigate(getRoute(n))
  }

  const handleReadAll = async () => {
    await markAllRead()
    setItems((prev) => prev.map((n) => ({ ...n, is_read: true })))
    setCount(0)
  }

  const formatDate = (iso: string) => {
    const diffMins = Math.floor((Date.now() - new Date(iso).getTime()) / 60_000)
    if (diffMins < 1) return 'Az önce'
    if (diffMins < 60) return `${diffMins} dk önce`
    const diffHours = Math.floor(diffMins / 60)
    if (diffHours < 24) return `${diffHours} sa önce`
    return new Date(iso).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' })
  }

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        className="relative p-1.5 text-zinc-500 hover:text-zinc-800 rounded-lg hover:bg-zinc-100"
      >
        <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round"
            d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6 6 0 10-12 0v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
        </svg>
        {count > 0 && (
          <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center px-1">
            {count > 9 ? '9+' : count}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-96 bg-white rounded-2xl shadow-2xl border border-zinc-100 z-50 overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-zinc-100">
            <div className="flex items-center gap-2">
              <p className="text-sm font-semibold text-zinc-800">Bildirimler</p>
              {count > 0 && (
                <span className="text-xs bg-red-100 text-red-600 font-semibold px-2 py-0.5 rounded-full">{count} okunmamış</span>
              )}
            </div>
            {count > 0 && (
              <button onClick={handleReadAll} className="text-xs text-zinc-500 hover:text-zinc-800 hover:underline">
                Tümünü okundu say
              </button>
            )}
          </div>

          <div className="max-h-[420px] overflow-y-auto divide-y divide-zinc-50">
            {items.length === 0 ? (
              <div className="py-12 text-center">
                <svg className="w-8 h-8 text-zinc-300 mx-auto mb-2" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6 6 0 10-12 0v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
                </svg>
                <p className="text-sm text-zinc-400">Henüz bildirim yok</p>
              </div>
            ) : (
              items.map((n) => (
                <button
                  key={n.id}
                  onClick={() => handleClick(n)}
                  className={`w-full text-left px-5 py-3.5 hover:bg-zinc-50 transition-colors flex gap-3 items-start ${n.is_read ? '' : 'bg-zinc-50/60'}`}
                >
                  <span className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${TYPE_COLOR[n.type] ?? 'text-zinc-500 bg-zinc-100'}`}>
                    <TypeIcon type={n.type} />
                  </span>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-zinc-800 leading-snug">{n.message}</p>
                    <p className="text-xs text-zinc-400 mt-1">{formatDate(n.created_at)}</p>
                  </div>
                  {!n.is_read && (
                    <span className="w-2 h-2 bg-emerald-500 rounded-full shrink-0 mt-2" />
                  )}
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
