import { useEffect, useState } from 'react'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import NotificationBell from '../components/NotificationBell'
import api from '../services/api'
import { exportExcel, getMizan, type MizanRow } from '../services/api'

const fmt = (n: number) =>
  n.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const currentQuarter = () => {
  const d = new Date()
  return { year: d.getFullYear(), quarter: Math.floor(d.getMonth() / 3) + 1 }
}

interface Client { freelancer_id: string; freelancer_name: string | null; freelancer_email: string }

export default function MizanPage() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const { year: initYear, quarter: initQ } = currentQuarter()
  const [year, setYear]         = useState(initYear)
  const [quarter, setQ]         = useState(initQ)
  const [rows, setRows]         = useState<MizanRow[]>([])
  const [period, setPeriod]     = useState('')
  const [loading, setLoading]   = useState(true)
  const [exporting, setExporting] = useState(false)
  const [clients, setClients]   = useState<Client[]>([])
  const [clientId, setClientId] = useState('')

  useEffect(() => {
    api.get<Client[]>('/accountant/clients').then((r) => setClients(r.data)).catch(() => {})
  }, [])

  const fetchMizan = async () => {
    setLoading(true)
    try {
      const r = await getMizan(year, quarter, clientId || undefined)
      setRows(r.data.rows)
      setPeriod(r.data.period)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchMizan() }, [year, quarter, clientId])

  const handleExport = async () => {
    setExporting(true)
    try {
      const r = await exportExcel(year, quarter, clientId || undefined)
      const url = URL.createObjectURL(new Blob([r.data]))
      const a = document.createElement('a')
      a.href = url
      a.download = `arti_${year}_Q${quarter}.xlsx`
      a.click()
      URL.revokeObjectURL(url)
    } finally {
      setExporting(false)
    }
  }

  const totalBorc   = rows.reduce((s, r) => s + r.borc, 0)
  const totalAlacak = rows.reduce((s, r) => s + r.alacak, 0)
  const totalBakiye = rows.reduce((s, r) => s + r.bakiye, 0)

  return (
    <div className="min-h-screen bg-gray-50">
      <AppSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <nav className="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-4">
        <button onClick={() => setSidebarOpen(true)} className="text-gray-400 hover:text-gray-700 p-1.5 rounded-lg hover:bg-gray-100">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <Logo />
        <span className="text-sm text-gray-500 ml-1">/ Mizan</span>
        <div className="ml-auto flex items-center gap-3">
          <NotificationBell />
        </div>
      </nav>

      <div className="max-w-4xl mx-auto px-4 py-10">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
          <div>
            <h1 className="text-2xl font-bold text-gray-800">Mizan</h1>
            {period && <p className="text-sm text-gray-500 mt-0.5">{period} dönemi</p>}
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            {clients.length > 0 && (
              <select
                value={clientId}
                onChange={(e) => setClientId(e.target.value)}
                className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
              >
                <option value="">Tüm Müşteriler</option>
                {clients.map((c) => (
                  <option key={c.freelancer_id} value={c.freelancer_id}>
                    {c.freelancer_name || c.freelancer_email}
                  </option>
                ))}
              </select>
            )}
            <select
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
            >
              {[2024, 2025, 2026].map((y) => <option key={y}>{y}</option>)}
            </select>
            <select
              value={quarter}
              onChange={(e) => setQ(Number(e.target.value))}
              className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
            >
              {[1, 2, 3, 4].map((q) => <option key={q} value={q}>Çeyrek {q}</option>)}
            </select>
            <button
              onClick={handleExport}
              disabled={exporting || rows.length === 0}
              className="flex items-center gap-1.5 bg-zinc-900 text-white px-4 py-1.5 rounded-lg text-sm font-medium hover:bg-zinc-800 disabled:opacity-50"
            >
              {exporting ? 'İndiriliyor...' : '↓ Excel'}
            </button>
          </div>
        </div>

        {loading ? (
          <p className="text-gray-400 text-sm text-center py-20">Yükleniyor...</p>
        ) : rows.length === 0 ? (
          <div className="bg-white rounded-2xl border border-gray-200 p-12 text-center">
            <p className="text-gray-400 text-sm">Bu dönemde onaylı fiş bulunamadı.</p>
          </div>
        ) : (
          <div className="bg-white rounded-2xl border border-gray-200 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-100 bg-gray-50">
                  <th className="text-left px-5 py-3 font-semibold text-gray-500 text-xs uppercase tracking-wider">Hesap Kodu</th>
                  <th className="text-right px-5 py-3 font-semibold text-gray-500 text-xs uppercase tracking-wider">Borç</th>
                  <th className="text-right px-5 py-3 font-semibold text-gray-500 text-xs uppercase tracking-wider">Alacak</th>
                  <th className="text-right px-5 py-3 font-semibold text-gray-500 text-xs uppercase tracking-wider">Bakiye</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {rows.map((row) => (
                  <tr key={row.account_code} className="hover:bg-gray-50 transition-colors">
                    <td className="px-5 py-3 font-mono text-gray-800 font-medium">{row.account_code}</td>
                    <td className="px-5 py-3 text-right text-gray-700">₺{fmt(row.borc)}</td>
                    <td className="px-5 py-3 text-right text-gray-700">₺{fmt(row.alacak)}</td>
                    <td className={`px-5 py-3 text-right font-semibold ${row.bakiye >= 0 ? 'text-green-700' : 'text-red-700'}`}>
                      ₺{fmt(row.bakiye)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t-2 border-gray-200 bg-gray-50 font-semibold">
                  <td className="px-5 py-3 text-gray-700">Toplam</td>
                  <td className="px-5 py-3 text-right text-gray-800">₺{fmt(totalBorc)}</td>
                  <td className="px-5 py-3 text-right text-gray-800">₺{fmt(totalAlacak)}</td>
                  <td className={`px-5 py-3 text-right ${totalBakiye >= 0 ? 'text-green-700' : 'text-red-700'}`}>
                    ₺{fmt(totalBakiye)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}
      </div>

    </div>
  )
}
