import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
} from 'recharts'
import { useAuthStore } from '../store/authStore'
import { getMyPartnership, inviteAccountant, getDashboardStats, getDashboardSummary } from '../services/api'
import type { Partnership, DashboardStats } from '../services/api'
import AppSidebar from '../components/AppSidebar'
import NotificationBell from '../components/NotificationBell'
import MessagesButton from '../components/MessagesButton'
import Logo from '../components/Logo'
import BeyanTakvimi from '../components/BeyanTakvimi'

const STATUS_META: Record<string, { label: string; color: string }> = {
  uploaded:  { label: 'Yüklendi',   color: '#a1a1aa' },
  processed: { label: 'İşlendi',    color: '#3b82f6' },
  reviewing: { label: 'İşlendi',    color: '#3b82f6' },
  approved:  { label: 'Onaylandı',  color: '#059669' },
  rejected:  { label: 'Reddedildi', color: '#dc2626' },
}
const STATUS_ORDER = ['uploaded', 'processed', 'approved', 'rejected']

function StatusTooltip({ active, payload }: { active?: boolean; payload?: any[] }) {
  if (!active || !payload?.length) return null
  const { name, value } = payload[0].payload
  return (
    <div className="bg-white border border-gray-200 rounded-lg px-3 py-2 shadow-sm text-sm">
      <p className="font-medium text-gray-800">{STATUS_META[name]?.label ?? name}</p>
      <p className="text-gray-500">{value} belge</p>
    </div>
  )
}

function BarTooltip({ active, payload, label }: { active?: boolean; payload?: any[]; label?: string }) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-white border border-gray-200 rounded-lg px-3 py-2 shadow-sm text-sm">
      <p className="font-medium text-gray-800">{label}</p>
      <p className="text-gray-500">{payload[0].value} belge</p>
    </div>
  )
}

export default function Dashboard() {
  const { user, logout } = useAuthStore()
  const navigate = useNavigate()
  const [partnership, setPartnership] = useState<Partnership | null | undefined>(undefined)
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [taxSummary, setTaxSummary] = useState<{ period: string; income: number; expense: number; vat_payable: number; provisional_tax: number; income_tax_estimate: number } | null>(null)
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)

  useEffect(() => {
    getMyPartnership().then((r) => setPartnership(r.data)).catch(() => setPartnership(null))
  }, [])

  useEffect(() => {
    if (partnership?.status === 'active') {
      getDashboardStats().then((r) => setStats(r.data)).catch(() => {})
      getDashboardSummary().then((r) => setTaxSummary(r.data)).catch(() => {})
    }
  }, [partnership?.status])

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccess('')
    setLoading(true)
    try {
      await inviteAccountant(email)
      setSuccess('Davet gönderildi. Muhasebecinin onaylaması bekleniyor.')
      setEmail('')
      const r = await getMyPartnership()
      setPartnership(r.data)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Davet gönderilemedi')
    } finally {
      setLoading(false)
    }
  }

  if (partnership === undefined) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <p className="text-gray-400 text-sm">Yükleniyor...</p>
      </div>
    )
  }

  const pieData = stats
    ? STATUS_ORDER.filter((s) => (stats.by_status[s] ?? 0) > 0).map((s) => ({ name: s, value: stats.by_status[s] }))
    : []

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
          <p className="text-xs font-semibold text-zinc-400 uppercase tracking-widest mb-1">Freelancer Paneli</p>
          <h1 className="text-xl font-bold leading-snug">
            {user?.full_name ? `Merhaba, ${user.full_name}` : 'Ana Sayfa'}
          </h1>
          <p className="text-zinc-400 text-sm mt-0.5">{user?.email}</p>
        </div>

        {/* Muhasebeci yok → davet */}
        {(!partnership || partnership.status === 'rejected') && (
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <h2 className="text-sm font-semibold text-gray-800 mb-1">Muhasebeci Davet Et</h2>
            <p className="text-sm text-gray-500 mb-4">
              Belge yüklemek için önce bir muhasebeci eşleşmeniz gerekiyor.
            </p>
            {error && <p className="text-sm text-red-600 mb-3">{error}</p>}
            {success && <p className="text-sm text-emerald-600 mb-3">{success}</p>}
            <form onSubmit={handleInvite} className="flex gap-2">
              <input
                type="email" required placeholder="muhasebeci@ornek.com"
                value={email} onChange={(e) => setEmail(e.target.value)}
                className="flex-1 border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
              />
              <button type="submit" disabled={loading}
                className="bg-zinc-900 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-zinc-800 disabled:opacity-50 transition-colors">
                {loading ? 'Gönderiliyor...' : 'Davet Et'}
              </button>
            </form>
          </div>
        )}

        {/* Bekleyen davet */}
        {partnership?.status === 'pending' && (
          <div className="bg-white rounded-xl border border-gray-200 p-6">
            <div className="flex items-center gap-3 mb-2">
              <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse shrink-0" />
              <h2 className="text-sm font-semibold text-gray-800">Davet Onay Bekliyor</h2>
            </div>
            <p className="text-sm text-gray-500 pl-5">
              Muhasebeci davetinizi henüz onaylamadı. Onayladıktan sonra belge yükleyebilirsiniz.
            </p>
            <p className="text-xs text-gray-400 pl-5 mt-2">
              Gönderilme: {new Date(partnership.invited_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })}
            </p>
          </div>
        )}

        {/* Aktif eşleşme */}
        {partnership?.status === 'active' && (
          <div className="space-y-4">

            {/* Muhasebeci kartı */}
            <div className="bg-white rounded-xl border border-gray-200 p-5">
              <p className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-3">Muhasebeciniz</p>
              <div className="flex items-center gap-3">
                <Link to="/accountant-profile" className="shrink-0">
                  <div className="w-10 h-10 rounded-full bg-gray-100 text-gray-600 flex items-center justify-center font-semibold text-sm hover:ring-2 hover:ring-zinc-400 transition-all">
                    {(partnership.accountant_name || partnership.accountant_email || '?')[0].toUpperCase()}
                  </div>
                </Link>
                <div className="flex-1 min-w-0">
                  <Link to="/accountant-profile" className="hover:underline">
                    <p className="text-sm font-semibold text-gray-800 truncate">
                      {partnership.accountant_name || partnership.accountant_email}
                    </p>
                  </Link>
                  {partnership.accountant_name && (
                    <p className="text-xs text-gray-400 truncate">{partnership.accountant_email}</p>
                  )}
                </div>
                <Link to="/messages"
                  className="shrink-0 text-xs border border-gray-200 text-gray-600 hover:bg-gray-50 px-3 py-1.5 rounded-lg transition-colors font-medium">
                  Mesaj Gönder
                </Link>
              </div>
            </div>

            {/* Hızlı erişim */}
            <div className="grid grid-cols-2 gap-3">
              <Link to="/documents"
                className="bg-blue-50 rounded-xl border border-blue-100 p-4 hover:border-blue-300 hover:shadow-sm transition-all group">
                <div className="flex items-center gap-2 mb-2">
                  <svg className="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" strokeWidth={1.75} viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                  <span className="text-sm font-semibold text-blue-800">Belgelerim</span>
                </div>
                <p className="text-xs text-blue-400">Fatura ve makbuzlarınız</p>
                {stats && <p className="text-xs text-blue-700 mt-1 font-semibold">{stats.total} belge</p>}
              </Link>
              <Link to="/tax"
                className="bg-emerald-50 rounded-xl border border-emerald-100 p-4 hover:border-emerald-300 hover:shadow-sm transition-all group">
                <div className="flex items-center gap-2 mb-2">
                  <svg className="w-4 h-4 text-emerald-600" fill="none" stroke="currentColor" strokeWidth={1.75} viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 14l2 2 4-4M7 4H5a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2V6a2 2 0 00-2-2h-2" />
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 14l2 2 4-4" />
                  </svg>
                  <span className="text-sm font-semibold text-emerald-800">Vergi Özeti</span>
                </div>
                <p className="text-xs text-emerald-400">KDV ve gelir vergisi tahmini</p>
              </Link>
            </div>

            {/* Vergi Durumu + Beyan Takvimi */}
            {taxSummary && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {/* Vergi özet kartı */}
                <div className="bg-white rounded-xl border border-gray-200 p-5">
                  <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-3">Bu Çeyrek Vergi Durumu</p>
                  <p className="text-xs text-gray-400 mb-3">{taxSummary.period}</p>
                  <div className="space-y-2">
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-500">Net Kazanç</span>
                      <span className="font-semibold text-gray-800">
                        ₺{(taxSummary.income - taxSummary.expense).toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-500">Ödenecek KDV</span>
                      <span className="font-semibold text-purple-700">
                        ₺{taxSummary.vat_payable.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-500">Geçici Vergi (tahmini)</span>
                      <span className="font-semibold text-amber-700">
                        ₺{taxSummary.provisional_tax.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </span>
                    </div>
                  </div>
                  <Link to="/tax"
                    className="mt-4 block text-center text-xs text-zinc-600 border border-zinc-200 rounded-lg py-1.5 hover:bg-zinc-50 transition-colors">
                    Detaylı Vergi Özeti →
                  </Link>
                </div>

                {/* Beyan takvimi */}
                <div className="bg-white rounded-xl border border-gray-200 p-5">
                  <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-3">Sıradaki Beyanlar</p>
                  <BeyanTakvimi limit={3} />
                </div>
              </div>
            )}

            {/* Grafikler */}
            {stats && stats.total > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="bg-white rounded-xl border border-gray-200 p-5">
                  <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-4">Belge Durumları</p>
                  <ResponsiveContainer width="100%" height={160}>
                    <PieChart>
                      <Pie data={pieData} cx="50%" cy="50%" innerRadius={45} outerRadius={68}
                        paddingAngle={2} dataKey="value" onClick={(d) => navigate(`/documents?status=${d.name}`)} cursor="pointer">
                        {pieData.map((entry) => (
                          <Cell key={entry.name} fill={STATUS_META[entry.name]?.color ?? '#cbd5e1'} />
                        ))}
                      </Pie>
                      <Tooltip content={<StatusTooltip />} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
                    {pieData.map((entry) => (
                      <button key={entry.name} onClick={() => navigate(`/documents?status=${entry.name}`)}
                        className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-800 transition-colors">
                        <span className="w-2 h-2 rounded-full shrink-0" style={{ background: STATUS_META[entry.name]?.color }} />
                        {STATUS_META[entry.name]?.label} ({entry.value})
                      </button>
                    ))}
                  </div>
                </div>

                <div className="bg-white rounded-xl border border-gray-200 p-5">
                  <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-4">Aylık Yüklenen Belge (Son 6 Ay)</p>
                  <ResponsiveContainer width="100%" height={160}>
                    <BarChart data={stats.monthly} barSize={16}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                      <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} width={18} />
                      <Tooltip content={<BarTooltip />} />
                      <Bar dataKey="count" fill="#059669" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Hiç belge yoksa */}
            {stats && stats.total === 0 && (
              <div className="bg-white rounded-xl border border-dashed border-gray-200 p-8 text-center">
                <p className="text-sm text-gray-500 font-medium">Henüz belge yüklemediniz</p>
                <p className="text-xs text-gray-400 mt-1 mb-4">İlk belgenizi yükleyerek başlayın.</p>
                <Link to="/documents"
                  className="inline-block bg-zinc-900 text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-zinc-800 transition-colors">
                  Belge Yükle
                </Link>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
