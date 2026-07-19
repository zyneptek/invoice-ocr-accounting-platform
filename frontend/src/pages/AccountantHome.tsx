import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import AppSidebar from '../components/AppSidebar'
import NotificationBell from '../components/NotificationBell'
import MessagesButton from '../components/MessagesButton'
import Logo from '../components/Logo'
import { useAuthStore } from '../store/authStore'
import api from '../services/api'

interface PendingDoc {
  id: string; file_name: string; status: string
  risk_flags: string[]; created_at: string
  owner_name: string; owner_id: string
}
interface UnreadClient {
  partnership_id: string; client_name: string
  client_email: string; unread_count: number
}
interface DashboardData {
  stats: {
    active_clients: number; pending_documents: number
    approved_this_month: number; rejected_this_month: number
    risky_documents: number; pending_invites: number
  }
  pending_documents: PendingDoc[]
  unread_messages: UnreadClient[]
}

function daysSince(iso: string) {
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000)
  if (days === 0) return 'Bugün'
  if (days === 1) return 'Dün'
  return `${days} gün önce`
}

interface StatCardProps {
  label: string; value: number
  to: string; badge?: number
  accent?: 'dark' | 'amber' | 'red' | 'emerald'
}

const ACCENT = {
  dark:    { card: 'bg-blue-50 border-blue-100 hover:border-blue-300',            num: 'text-blue-700',     lbl: 'text-blue-400'       },
  amber:   { card: 'bg-amber-50 border-amber-100 hover:border-amber-300',       num: 'text-amber-700',    lbl: 'text-amber-500/80'   },
  red:     { card: 'bg-red-50 border-red-100 hover:border-red-300',             num: 'text-red-600',      lbl: 'text-red-400'        },
  emerald: { card: 'bg-emerald-50 border-emerald-100 hover:border-emerald-300', num: 'text-emerald-700',  lbl: 'text-emerald-500/80' },
}

function StatCard({ label, value, to, badge, accent = 'dark' }: StatCardProps) {
  const navigate = useNavigate()
  const a = ACCENT[accent]
  return (
    <button onClick={() => navigate(to)}
      className={`relative rounded-xl border p-4 text-left hover:shadow-sm transition-all ${a.card}`}>
      {badge != null && badge > 0 && (
        <span className="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center px-1">
          {badge > 99 ? '99+' : badge}
        </span>
      )}
      <p className={`text-2xl font-bold tabular-nums ${a.num}`}>{value}</p>
      <p className={`text-xs mt-1 ${a.lbl}`}>{label}</p>
    </button>
  )
}

export default function AccountantHome() {
  const { user, logout } = useAuthStore()
  const navigate = useNavigate()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [data, setData] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetch = () => api.get<DashboardData>('/accountant/dashboard').then((r) => setData(r.data)).finally(() => setLoading(false))
    fetch()
    const iv = setInterval(fetch, 6000)
    return () => clearInterval(iv)
  }, [])

  const stats = data?.stats
  const now = new Date()
  const cm = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`

  return (
    <div className="min-h-screen bg-gray-50">
      <AppSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <nav className="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-3">
        <button onClick={() => setSidebarOpen(true)} className="text-gray-400 hover:text-gray-700 p-1.5 rounded-lg hover:bg-gray-100">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <Logo />
        <div className="ml-auto flex items-center gap-2">
          <MessagesButton />
          <NotificationBell />
          <button onClick={logout} className="text-xs text-gray-400 hover:text-gray-700 px-2 py-1.5 rounded-lg hover:bg-gray-100 transition-colors">
            Çıkış
          </button>
        </div>
      </nav>

      <div className="max-w-5xl mx-auto px-6 py-8">

        {/* Hero */}
        <div className="bg-zinc-900 rounded-2xl px-6 py-5 mb-6 text-white">
          <p className="text-xs font-semibold text-zinc-400 uppercase tracking-widest mb-1">Muhasebeci Paneli</p>
          <h1 className="text-xl font-bold leading-snug">
            {user?.full_name ? `Merhaba, ${user.full_name}` : 'Ana Sayfa'}
          </h1>
          <p className="text-zinc-400 text-sm mt-0.5">{user?.email}</p>
        </div>

        {loading ? (
          <p className="text-gray-400 text-sm text-center py-20">Yükleniyor...</p>
        ) : (
          <div className="space-y-5">

            {/* Özet metrikler */}
            <div className="grid grid-cols-3 gap-3">
              <StatCard label="Aktif Müşteri"  value={stats?.active_clients ?? 0}    to="/accountant/clients"          badge={stats?.pending_invites} accent="dark" />
              <StatCard label="Bekleyen Belge" value={stats?.pending_documents ?? 0} to="/accountant?status=processed" accent="amber" />
              <StatCard label="Riskli Belge"   value={stats?.risky_documents ?? 0}   to="/accountant?risky=true"       accent="red" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <StatCard label="Bu Ay Onaylanan"  value={stats?.approved_this_month ?? 0} to={`/accountant?status=approved&month=${cm}`}  accent="emerald" />
              <StatCard label="Bu Ay Reddedilen" value={stats?.rejected_this_month ?? 0} to={`/accountant?status=rejected&month=${cm}`}  accent="red" />
            </div>

            {/* Bekleyen belgeler */}
            <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
              <div className="flex items-center justify-between px-5 py-3.5 border-b border-gray-100">
                <p className="text-sm font-semibold text-gray-800">Onay Bekleyen Belgeler</p>
                <button onClick={() => navigate('/accountant')} className="text-xs text-zinc-500 hover:text-zinc-800 hover:underline">
                  Tümünü Gör
                </button>
              </div>
              {!data?.pending_documents.length ? (
                <div className="px-5 py-10 text-center">
                  <p className="text-sm text-gray-400">Bekleyen belge yok</p>
                </div>
              ) : (
                <div className="divide-y divide-gray-50">
                  {data.pending_documents.map((doc) => (
                    <button key={doc.id} onClick={() => navigate(`/accountant?doc=${doc.id}`)}
                      className="w-full text-left px-5 py-3 hover:bg-gray-50 transition-colors flex items-center gap-4">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <p className="text-sm font-medium text-gray-800 truncate">{doc.file_name}</p>
                          {doc.risk_flags.length > 0 && (
                            <span className="text-xs text-orange-500 shrink-0 font-medium">
                              {doc.risk_flags.length} risk
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-gray-400 mt-0.5">{doc.owner_name}</p>
                      </div>
                      <span className="text-xs text-gray-400 shrink-0">{daysSince(doc.created_at)}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Okunmamış mesajlar */}
            {(data?.unread_messages.length ?? 0) > 0 && (
              <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
                <div className="flex items-center justify-between px-5 py-3.5 border-b border-gray-100">
                  <p className="text-sm font-semibold text-gray-800">Okunmamış Mesajlar</p>
                  <button onClick={() => navigate('/messages')} className="text-xs text-zinc-500 hover:text-zinc-800 hover:underline">
                    Tümünü Gör
                  </button>
                </div>
                <div className="divide-y divide-gray-50">
                  {data!.unread_messages.map((c) => (
                    <button key={c.partnership_id} onClick={() => navigate('/messages')}
                      className="w-full text-left px-5 py-3 hover:bg-gray-50 transition-colors flex items-center gap-3">
                      <div className="w-8 h-8 rounded-full bg-gray-100 text-gray-600 flex items-center justify-center font-semibold text-sm shrink-0">
                        {c.client_name[0].toUpperCase()}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-gray-800 truncate">{c.client_name}</p>
                        <p className="text-xs text-gray-400 truncate">{c.client_email}</p>
                      </div>
                      <span className="shrink-0 min-w-[20px] h-[20px] bg-zinc-800 text-white text-[11px] font-bold rounded-full flex items-center justify-center px-1">
                        {c.unread_count}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Hiç müşteri yok */}
            {stats?.active_clients === 0 && (
              <div className="bg-white rounded-xl border border-dashed border-gray-200 p-8 text-center">
                <p className="text-sm text-gray-500 font-medium">Henüz aktif müşteriniz yok</p>
                <p className="text-xs text-gray-400 mt-1">Freelancer'lar sizi e-posta ile davet ettiğinde bildirim alacaksınız.</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
