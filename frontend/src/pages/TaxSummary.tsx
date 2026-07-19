import { useEffect, useState } from 'react'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import NotificationBell from '../components/NotificationBell'
import MessagesButton from '../components/MessagesButton'
import BeyanTakvimi from '../components/BeyanTakvimi'
import { getTaxSummary, getAccountantTaxSummary, type TaxSummary } from '../services/api'
import { useAuthStore } from '../store/authStore'
import api from '../services/api'

const fmt = (n: number) =>
  n.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

interface ClientOption { id: string; name: string }

const now = new Date()
const THIS_YEAR = now.getFullYear()
const THIS_Q    = Math.floor(now.getMonth() / 3) + 1

function Row({ label, value, sub, bold, color }: { label: string; value: string; sub?: string; bold?: boolean; color?: string }) {
  return (
    <div className="flex items-center justify-between py-2.5 border-b border-gray-50 last:border-0">
      <div>
        <span className={`text-sm ${bold ? 'font-semibold text-gray-800' : 'text-gray-600'}`}>{label}</span>
        {sub && <p className="text-xs text-gray-400 mt-0.5">{sub}</p>}
      </div>
      <span className={`text-sm font-semibold tabular-nums ${color ?? (bold ? 'text-gray-900' : 'text-gray-700')}`}>
        {value}
      </span>
    </div>
  )
}

function Section({ title, accent, children }: { title: string; accent: string; children: React.ReactNode }) {
  return (
    <div className="bg-white rounded-2xl border border-gray-200 overflow-hidden">
      <div className={`px-5 py-3 border-b border-gray-100 ${accent}`}>
        <p className="text-xs font-bold uppercase tracking-wider">{title}</p>
      </div>
      <div className="px-5">{children}</div>
    </div>
  )
}

export default function TaxSummaryPage() {
  const { user } = useAuthStore()
  const isAccountant = user?.role === 'accountant'

  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [year, setYear]       = useState(THIS_YEAR)
  const [quarter, setQuarter] = useState(THIS_Q)
  const [data, setData]       = useState<TaxSummary | null>(null)
  const [loading, setLoading] = useState(false)

  const [clients, setClients]         = useState<ClientOption[]>([])
  const [selectedClient, setSelectedClient] = useState<string>('')

  useEffect(() => {
    if (!isAccountant) return
    api.get<{ freelancer_id: string; freelancer_email: string; freelancer_name: string | null }[]>('/accountant/clients')
      .then((r) => {
        const opts = r.data.map((c) => ({
          id: c.freelancer_id,
          name: c.freelancer_name || c.freelancer_email,
        }))
        setClients(opts)
        if (opts.length > 0) setSelectedClient(opts[0].id)
      })
      .catch(() => {})
  }, [isAccountant])

  useEffect(() => {
    if (isAccountant && !selectedClient) return
    setLoading(true)
    const req = isAccountant
      ? getAccountantTaxSummary(selectedClient, year, quarter)
      : getTaxSummary(year, quarter)
    req.then((r) => setData(r.data)).finally(() => setLoading(false))
  }, [year, quarter, selectedClient, isAccountant])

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
        <span className="text-sm text-gray-400 ml-1">/ Vergi Özeti</span>
        <div className="ml-auto flex items-center gap-2 flex-wrap justify-end">
          {isAccountant && clients.length > 0 && (
            <select
              value={selectedClient}
              onChange={(e) => setSelectedClient(e.target.value)}
              className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
            >
              {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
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
            onChange={(e) => setQuarter(Number(e.target.value))}
            className="border border-gray-200 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
          >
            {[1, 2, 3, 4].map((q) => <option key={q} value={q}>Çeyrek {q}</option>)}
          </select>
          <MessagesButton />
          <NotificationBell />
        </div>
      </nav>

      <div className="max-w-3xl mx-auto px-6 py-8">
        {isAccountant && clients.length === 0 ? (
          <p className="text-gray-400 text-sm text-center py-20">Aktif müşteri bulunamadı.</p>
        ) : loading ? (
          <p className="text-gray-400 text-sm text-center py-20">Yükleniyor...</p>
        ) : !data ? (
          <p className="text-gray-400 text-sm text-center py-20">Vergi özeti alınamadı.</p>
        ) : (
          <>
            {/* Hero */}
            <div className="bg-zinc-900 rounded-2xl px-6 py-5 mb-6 text-white">
              <p className="text-xs font-semibold text-zinc-400 uppercase tracking-widest mb-1">Vergi Özeti</p>
              <h1 className="text-xl font-bold">{data.period_label} dönemi</h1>
              <p className="text-zinc-400 text-xs mt-1">OCR + onaylanan belgeler dahil</p>
            </div>

            {/* Gelir / Gider / Net */}
            <div className="grid grid-cols-3 gap-3 mb-4">
              <div className="bg-emerald-50 border border-emerald-100 rounded-2xl p-4">
                <p className="text-xs font-medium text-emerald-600 uppercase tracking-wider">Gelir</p>
                <p className="text-lg font-bold text-emerald-700 mt-1 tabular-nums">₺{fmt(data.income)}</p>
              </div>
              <div className="bg-red-50 border border-red-100 rounded-2xl p-4">
                <p className="text-xs font-medium text-red-500 uppercase tracking-wider">Gider</p>
                <p className="text-lg font-bold text-red-600 mt-1 tabular-nums">₺{fmt(data.expense)}</p>
              </div>
              <div className={`border rounded-2xl p-4 ${data.net_income >= 0 ? 'bg-blue-50 border-blue-100' : 'bg-red-50 border-red-100'}`}>
                <p className={`text-xs font-medium uppercase tracking-wider ${data.net_income >= 0 ? 'text-blue-600' : 'text-red-500'}`}>Net</p>
                <p className={`text-lg font-bold mt-1 tabular-nums ${data.net_income >= 0 ? 'text-blue-700' : 'text-red-600'}`}>
                  ₺{fmt(data.net_income)}
                </p>
              </div>
            </div>

            {/* KDV */}
            <div className="mb-4">
              <Section title="KDV Durumu" accent="text-zinc-500">
                <Row label="Hesaplanan KDV" sub="Satışlardan" value={`₺${fmt(data.vat_collected)}`} />
                <Row label="İndirilecek KDV" sub="Alışlardan" value={`- ₺${fmt(data.vat_deductible)}`} />
                <Row label="Ödenecek KDV" value={`₺${fmt(data.vat_payable)}`} bold color={data.vat_payable > 0 ? 'text-purple-700' : 'text-emerald-700'} />
              </Section>
            </div>

            {/* Stopaj: Gerçek Tahsilat Özeti — sadece stopaj varsa */}
            {data.stopaj_total > 0 && (
              <div className="mb-4">
                <div className="bg-teal-50 border border-teal-200 rounded-2xl px-5 py-4">
                  <p className="text-xs font-bold uppercase tracking-wider text-teal-700 mb-3">Gerçek Tahsilat (Stopaj Özeti)</p>
                  <div className="flex items-center gap-2 text-sm">
                    <div className="flex-1 bg-white border border-teal-100 rounded-xl px-3 py-2 text-center">
                      <p className="text-xs text-gray-500 mb-0.5">Brüt Gelir</p>
                      <p className="font-bold text-gray-800 tabular-nums">₺{fmt(data.income)}</p>
                    </div>
                    <span className="text-gray-400 font-medium">−</span>
                    <div className="flex-1 bg-white border border-teal-100 rounded-xl px-3 py-2 text-center">
                      <p className="text-xs text-gray-500 mb-0.5">Kesilen Stopaj (%20)</p>
                      <p className="font-bold text-red-600 tabular-nums">₺{fmt(data.stopaj_total)}</p>
                    </div>
                    <span className="text-gray-400 font-medium">=</span>
                    <div className="flex-1 bg-teal-700 rounded-xl px-3 py-2 text-center">
                      <p className="text-xs text-teal-200 mb-0.5">Net Tahsilat</p>
                      <p className="font-bold text-white tabular-nums">₺{fmt(data.income - data.stopaj_total)}</p>
                    </div>
                  </div>
                  <p className="text-xs text-teal-600 mt-2">Stopaj müşteri tarafından devlete peşin yatırılır; geçici vergiden mahsup edilir.</p>
                </div>
              </div>
            )}

            {/* Yurtdışı Kazanç İstisnası — sadece varsa */}
            {data.foreign_income > 0 && (
              <div className="mb-4">
                <Section title="Yurtdışı Kazanç İstisnası" accent="text-blue-600">
                  <Row label="Yurtdışı Gelir" sub="is_foreign işaretli fişler" value={`₺${fmt(data.foreign_income)}`} />
                  <Row label="İstisna Tutarı" sub="%50 muafiyet — GVK Md.89/14" value={`- ₺${fmt(data.foreign_exemption)}`} color="text-blue-600" />
                </Section>
              </div>
            )}

            {/* Genç Girişimci Muafiyeti — sadece hak kazanıldıysa */}
            {data.genc_girisimci_eligible && (
              <div className="mb-4 bg-emerald-50 border border-emerald-200 rounded-2xl px-5 py-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-wider text-emerald-700 mb-1">Genç Girişimci Muafiyeti</p>
                    <p className="text-xs text-emerald-600">GVK Mükerrer Md.20 — Bu dönem muafiyet tutarı:</p>
                    <p className="text-xl font-bold text-emerald-800 tabular-nums mt-1">₺{fmt(data.genc_girisimci_exemption)}</p>
                    <p className="text-xs text-gray-500 mt-0.5">
                      Yıllık 230.000 ₺ tavanına kadar gelir vergisinden muafsınız.
                    </p>
                  </div>
                  <span className="text-2xl mt-1">🎓</span>
                </div>
              </div>
            )}

            {/* Vergi Tahmini */}
            <div className="mb-4">
              <Section title="Vergi Tahmini" accent="text-amber-600">
                <Row label="Net Kazanç" value={`₺${fmt(data.net_income)}`} />
                {data.foreign_exemption > 0 && (
                  <Row label="Yurtdışı İstisnası" sub="GVK Md.89/14" value={`- ₺${fmt(data.foreign_exemption)}`} color="text-blue-600" />
                )}
                {data.genc_girisimci_exemption > 0 && (
                  <Row label="Genç Girişimci Muafiyeti" sub="GVK Mükerrer Md.20" value={`- ₺${fmt(data.genc_girisimci_exemption)}`} color="text-emerald-600" />
                )}
                <Row label="Vergilendirilebilir Kazanç" value={`₺${fmt(data.taxable_income)}`} bold />
                <Row label="Geçici Vergi (Brüt)" sub="Vergilendirilebilir kazancın %25'i (2026)" value={`₺${fmt(data.provisional_tax)}`} />
                <Row label="Kesilen Stopaj" sub="Müşteri tarafından devlete ödendi" value={`- ₺${fmt(data.stopaj_total)}`} color="text-teal-600" />
                <Row label="Ödenecek Geçici Vergi" sub="Stopaj mahsup edildi" value={`₺${fmt(data.provisional_tax_after_stopaj)}`} bold color="text-amber-700" />
                <Row label="Gelir Vergisi Tahmini" sub="Yıllık dilim tablosuna göre, çeyreklik" value={`₺${fmt(data.income_tax_estimate)}`} />
              </Section>
            </div>

            {/* Beyan Takvimi — yalnız freelancer */}
            {!isAccountant && (
              <div className="mb-4">
                <div className="bg-white rounded-2xl border border-gray-200 overflow-hidden">
                  <div className="px-5 py-3 border-b border-gray-100">
                    <p className="text-xs font-bold uppercase tracking-wider text-zinc-500">Sıradaki Beyanlar</p>
                  </div>
                  <div className="p-4">
                    <BeyanTakvimi />
                  </div>
                </div>
              </div>
            )}

            {/* Actionable kutu — yalnız freelancer */}
            {!isAccountant && data.provisional_tax_after_stopaj > 0 && (
              <div className="mb-4 bg-amber-50 border border-amber-200 rounded-2xl px-5 py-4">
                <p className="text-xs font-bold uppercase tracking-wider text-amber-600 mb-1">Bu Dönem Yapılacaklar</p>
                <p className="text-sm text-gray-700">
                  Bu çeyrek için tahmini ödenecek geçici vergi:{' '}
                  <span className="font-semibold text-amber-700">₺{fmt(data.provisional_tax_after_stopaj)}</span>
                </p>
                <p className="text-xs text-gray-500 mt-1">
                  Beyanname ve ödeme son tarihleri için yukarıdaki takvimi takip edin.
                  Muhasebeci onayı gerektirir.
                </p>
              </div>
            )}

            {/* Nasıl hesaplandı */}
            <div className="bg-white rounded-2xl border border-gray-200 p-5">
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Nasıl Hesaplandı?</p>
              <ul className="text-sm text-gray-500 space-y-1.5 list-disc list-inside">
                <li>Onaylanan belgeler kesinleşir; reddedilenler hesaplamadan çıkarılır.</li>
                <li>KDV: Hesaplanan − İndirilecek = Ödenecek</li>
                <li>Yurtdışı istisnası: Muhasebeci "yurtdışı kazanç" işaretlediği fişin %50'si vergi dışı (GVK Md.89/14).</li>
                <li>Genç girişimci: Serbest mesleğe başladığında 29 yaş altı freelancer, ilk 3 yıl 230.000 ₺'ye kadar muaf (GVK Mükerrer Md.20).</li>
                <li>Geçici vergi (brüt): Vergilendirilebilir kazancın %25'i (2026 oranı)</li>
                <li>Stopaj mahsubu: Müşterilerin ödediği %20 stopaj, brüt geçici vergiden düşülür.</li>
                <li>Gelir vergisi: 2026 yıllık dilim tablosuna göre, çeyreğe bölünür.</li>
              </ul>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
