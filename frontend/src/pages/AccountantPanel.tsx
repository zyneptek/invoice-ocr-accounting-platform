import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useAuthStore } from '../store/authStore'
import api from '../services/api'
import { getPendingInvites, acceptInvite, rejectInvite } from '../services/api'
import type { Partnership } from '../services/api'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import MessageThread from '../components/MessageThread'
import NotificationBell from '../components/NotificationBell'
import MessagesButton from '../components/MessagesButton'

interface AccountingEntry {
  id: string
  entry_type: string
  account_code: string | null
  amount: number | null
  vat_amount: number | null
  vat_rate: number | null
  stopaj_amount: number | null
  is_foreign: boolean
  supplier_name: string | null
  doc_number: string | null
  entry_date: string | null
  status: string
}

interface Document {
  id: string
  file_name: string
  file_type: string
  status: string
  confidence_score: number | null
  risk_flags: string[] | null
  ocr_data: Record<string, any> | null
  doc_category: string | null
  created_at: string
  owner_id: string
  owner_email: string
  owner_name: string | null
  accounting_entry: AccountingEntry | null
}

interface ManualEntryOut {
  id: string
  freelancer_id: string
  entry_type: string
  debit_account: string | null
  credit_account: string | null
  amount: number
  description: string
  period: string
  total_months: number | null
  month_index: number | null
  created_at: string
}

const DOC_CATEGORY_LABELS: Record<string, string> = {
  gider_faturasi: 'Gider Faturası',
  gelir_belgesi:  'Gelir Belgesi',
  kira:           'Kira',
  ekipman:        'Ekipman',
  sozlesme:       'Sözleşme',
  diger:          'Diğer',
}

const ENTRY_TYPE_LABELS: Record<string, string> = {
  stopaj:    'Stopaj',
  amortisman:'Amortisman',
  kdv_beyan: 'KDV Beyanı',
  manuel:    'Manuel',
}

const ENTRY_PRESETS: Record<string, { debit: string; credit: string }> = {
  stopaj:    { debit: '360', credit: '100' },
  amortisman:{ debit: '770', credit: '257' },
  kdv_beyan: { debit: '391', credit: '360' },
  manuel:    { debit: '',    credit: ''    },
}

const STATUS_META: Record<string, { label: string; color: string }> = {
  uploaded:   { label: 'Yüklendi',   color: 'bg-zinc-100 text-zinc-600'       },
  processed:  { label: 'İşlendi',    color: 'bg-blue-100 text-blue-700'       },
  approved:   { label: 'Onaylandı',  color: 'bg-emerald-100 text-emerald-700' },
  rejected:   { label: 'Reddedildi', color: 'bg-red-100 text-red-700'         },
}

const RISK_META: Record<string, string> = {
  duplicate: 'Mükerrer', low_confidence: 'Düşük Güven', wrong_recipient: 'Yanlış Alıcı/Veren',
  amount_anomaly: 'Tutar Anomalisi', old_document: 'Eski Belge',
  vat_mismatch: 'KDV Tutarsızlığı', irrelevant_document: 'Alakasız Belge',
  stopaj_missing: 'Stopaj Eksik', smm_sequence_gap: 'SMM Sıra Boşluğu',
  quarterly_income_spike: 'Gelir Artışı',
}

const RISK_DETAIL: Record<string, { title: string; desc: string; action: string }> = {
  duplicate: {
    title: 'Mükerrer Belge',
    desc: 'Aynı belge numarası ve tarihe sahip başka bir belge daha önce yüklenmiş. Aynı fatura iki kez işlenmeye çalışılıyor olabilir.',
    action: 'Önceki belgeyi kontrol edin, gereksizse birisini reddedin.',
  },
  low_confidence: {
    title: 'Düşük OCR Güveni',
    desc: 'OCR motoru belgedeki metni %70\'in altında güvenle okudu. Bazı alanlar hatalı veya eksik olabilir.',
    action: 'OCR sonuçlarını manuel olarak kontrol edin ve gerekirse düzeltin.',
  },
  amount_anomaly: {
    title: 'Tutar Anomalisi',
    desc: 'Bu belgedeki toplam tutar, müşterinin son 90 günlük fatura ortalamasının 3 katını aşıyor. Olağandışı büyük bir işlem söz konusu olabilir.',
    action: 'Tutarın doğruluğunu müşteriyle teyit edin.',
  },
  old_document: {
    title: 'Eski Belge',
    desc: 'Belgede görünen tarih 2 yıldan daha eski. Güncel döneme ait olmayan bir belge yüklenmiş olabilir.',
    action: 'Belgenin doğru döneme ait olup olmadığını kontrol edin.',
  },
  vat_mismatch: {
    title: 'KDV Tutarsızlığı',
    desc: 'Belgedeki KDV tutarı, net tutar × KDV oranı hesabıyla uyuşmuyor. OCR hatalı okumuş ya da belgede yanlış bir KDV hesabı yapılmış olabilir.',
    action: 'OCR\'daki net tutar, KDV oranı ve KDV tutarını kontrol edip gerekirse düzeltin.',
  },
  irrelevant_document: {
    title: 'Alakasız Belge',
    desc: 'OCR belgeyi başarıyla okudu ancak fatura numarası, net tutar veya toplam tutar gibi temel fatura alanları çıkarılamadı. Yüklenen belge fatura olmayabilir.',
    action: 'Müşteriyle iletişime geçin. Belge kira sözleşmesi, banka dekontu gibi farklı bir belge türüyse OCR alanlarını manuel doldurun veya reddedin.',
  },
  stopaj_missing: {
    title: 'Stopaj Kesintisi Görünmüyor',
    desc: 'Bu gelir belgesinde (SMM) toplam tahsilat tutarı, %20 stopaj kesintisi yapılmamış gibi hesaplanmış. Müşteri firma GVK 94. madde kapsamında %20 stopaj kesmek zorundadır.',
    action: 'Müşteriyle belgeyi teyit edin. Stopaj kesilmediyse beyan düzeltmesi gerekebilir. Fişteki stopaj tutarını manuel olarak ayarlayın.',
  },
  smm_sequence_gap: {
    title: 'SMM Sıra Numarası Boşluğu',
    desc: 'Bu serbest meslek makbuzunun önceki sıra numarasına sahip bir belge sistemde bulunamadı. Numaralama sürekliliği vergi mevzuatınca zorunludur; boşluk beyan edilmemiş gelire işaret edebilir.',
    action: 'Eksik numaralı makbuz(lar)ı kontrol edin. Kayıp varsa muhasebe kaydını tamamlayın.',
  },
  quarterly_income_spike: {
    title: 'Çeyreklik Gelir Artışı',
    desc: 'Bu çeyrekteki toplam gelir, önceki çeyreğin 2 katını aşıyor. Bu durum geçici vergi yüküne önemli etki yapabilir.',
    action: 'Freelancer\'ı geçici vergi yükü konusunda bilgilendirin. Gerekirse peşin vergi karşılığı ayırmasını önerin.',
  },
  wrong_recipient: {
    title: 'Yanlış Alıcı / Düzenleyen',
    desc: 'Belgede geçen isim veya vergi numarası, freelancer\'ın profilindekiyle eşleşmiyor. Belge başka birine ait olabilir.',
    action: 'Freelancer ile belgeyi teyit edin. Yanlış belge yüklenmiş olabilir.',
  },
}

const REJECTION_CATEGORIES = [
  { value: 'eksik_bilgi', label: 'Eksik Bilgi' },
  { value: 'yanlis_belge', label: 'Yanlış Belge' },
  { value: 'mukerrer', label: 'Mükerrer' },
  { value: 'gecersiz', label: 'Geçersiz' },
  { value: 'diger', label: 'Diğer' },
]

function EntryDisplay({ entry, ocrData }: { entry: AccountingEntry; ocrData: Record<string, any> | null }) {
  const stopajCalculated = !!entry.stopaj_amount && !ocrData?.stopaj_amount
  const stopajRateLabel = (ocrData?.stopaj_amount && ocrData?.net_amount)
    ? `Stopaj (%${Math.round((ocrData.stopaj_amount / ocrData.net_amount) * 100)})`
    : 'Stopaj (%20)'
  const rows: [string, string | null | undefined, boolean?][] = [
    ['Tür',        entry.entry_type === 'income' ? 'Gelir' : 'Gider'],
    ['Hesap Kodu', entry.account_code],
    ['Net Tutar',  entry.amount ? `₺${Number(entry.amount).toLocaleString('tr-TR')}` : '—'],
    ['KDV',        entry.vat_amount ? `₺${Number(entry.vat_amount).toLocaleString('tr-TR')}` : '—'],
    ...(entry.stopaj_amount
      ? [[stopajRateLabel, `₺${Number(entry.stopaj_amount).toLocaleString('tr-TR')}`, stopajCalculated] as [string, string, boolean]]
      : []),
    ['Firma',      entry.supplier_name],
    ['Tarih',      entry.entry_date],
  ]
  return (
    <div className="grid grid-cols-2 gap-2.5 text-sm">
      {rows.map(([label, value, highlight]) => (
        <div key={label}>
          <p className="text-gray-400 text-xs">{label}</p>
          <p className={`font-medium mt-0.5 ${highlight ? 'text-orange-600' : 'text-gray-800'}`}>{value || '—'}</p>
        </div>
      ))}
    </div>
  )
}

const OCR_FIELDS = [
  { key: 'company_name',  label: 'Firma', type: 'text' },
  { key: 'doc_number',    label: 'Belge No', type: 'text' },
  { key: 'doc_date',      label: 'Tarih', type: 'text' },
  { key: 'net_amount',    label: 'Net Tutar (₺)', type: 'number' },
  { key: 'vat_rate',      label: 'KDV Oranı (0-1)', type: 'number' },
  { key: 'stopaj_amount', label: 'Stopaj Tutarı (₺)', type: 'number' },
  { key: 'total_amount',  label: 'Toplam (₺)', type: 'number' },
]

export default function AccountantPanel() {
  const { user } = useAuthStore()
  const [searchParams] = useSearchParams()
  const [sidebarOpen, setSidebarOpen]   = useState(false)
  const [listCollapsed, setListCollapsed] = useState(false)
  const [previewFullscreen, setPreviewFullscreen] = useState(false)
  const [docs, setDocs]                 = useState<Document[]>([])
  const [selected, setSelected]         = useState<Document | null>(null)
  const [loading, setLoading]           = useState(true)
  const [statusFilter, setStatusFilter] = useState(() => searchParams.get('status') ?? '')
  const [riskyFilter, setRiskyFilter]   = useState(() => searchParams.get('risky') === 'true')
  const [monthFilter, setMonthFilter]   = useState(() => searchParams.get('month') ?? '')
  const [previewUrl, setPreviewUrl]     = useState<string | null>(null)
  const [rejectModal, setRejectModal]   = useState(false)
  const [rejectForm, setRejectForm]     = useState({ category: 'eksik_bilgi', reason: '' })
  const [editMode, setEditMode]         = useState(false)
  const [entryEdit, setEntryEdit]       = useState<Partial<AccountingEntry>>({})
  const [ocrEditMode, setOcrEditMode]   = useState(false)
  const [ocrEdit, setOcrEdit]           = useState<Record<string, any>>({})
  const [pendingInvites, setPendingInvites] = useState<Partnership[]>([])
  const [clients, setClients] = useState<{ freelancer_id: string; freelancer_name: string | null; freelancer_email: string }[]>([])
  const [clientFilter, setClientFilter] = useState('')
  const [availableMonths, setAvailableMonths] = useState<string[]>([])
  const [riskModal, setRiskModal] = useState(false)
  const [manualModal, setManualModal] = useState(false)
  const [manualEntries, setManualEntries] = useState<ManualEntryOut[]>([])
  const [manualForm, setManualForm] = useState({
    entry_type: 'stopaj',
    debit_account: '',
    credit_account: '',
    amount: '',
    description: '',
    period: new Date().toISOString().slice(0, 7),
    total_months: '',
  })
  const [manualSaving, setManualSaving] = useState(false)
  const [manualFreelancerId, setManualFreelancerId] = useState<string | null>(null)

  // Resizable bottom panel
  const [bottomPct, setBottomPct] = useState(35)
  const dragging = useRef(false)
  const mainRef  = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!dragging.current || !mainRef.current) return
      const rect = mainRef.current.getBoundingClientRect()
      const fromBottom = rect.bottom - e.clientY
      const pct = Math.min(65, Math.max(15, (fromBottom / rect.height) * 100))
      setBottomPct(pct)
    }
    const onUp = () => { dragging.current = false }
    document.addEventListener('mousemove', onMove)
    document.addEventListener('mouseup', onUp)
    return () => {
      document.removeEventListener('mousemove', onMove)
      document.removeEventListener('mouseup', onUp)
    }
  }, [])

  const selectedRef = useRef<Document | null>(null)
  selectedRef.current = selected

  const fetchDocs = async () => {
    try {
      const params: Record<string, string | boolean> = {}
      if (statusFilter) params.status = statusFilter
      if (riskyFilter) params.risky = true
      if (monthFilter) params.month = monthFilter
      if (clientFilter) params.freelancer_id = clientFilter
      const res = await api.get<Document[]>('/accountant/documents', { params })
      setDocs(res.data)
      if (!monthFilter) {
        setAvailableMonths(
          Array.from(new Set(res.data.map((d) => (d.ocr_data?.doc_date ?? d.created_at).slice(0, 7))))
            .sort((a, b) => b.localeCompare(a))
        )
      }
      const cur = selectedRef.current
      if (cur) {
        const updated = res.data.find((d) => d.id === cur.id)
        if (updated && JSON.stringify(updated) !== JSON.stringify(cur)) {
          setSelected(updated)
        }
      }
    } catch { /* sessiz */ }
    finally { setLoading(false) }
  }

  const fetchInvites = async () => {
    try { const res = await getPendingInvites(); setPendingInvites(res.data) } catch { /* sessiz */ }
  }

  useEffect(() => {
    const init = async () => {
      try {
        const initStatus = searchParams.get('status') ?? ''
        const initMonth  = searchParams.get('month') ?? ''
        const params: Record<string, string | boolean> = {}
        if (initStatus) params.status = initStatus
        if (initMonth)  params.month  = initMonth
        if (searchParams.get('risky') === 'true') params.risky = true
        const res = await api.get<Document[]>('/accountant/documents', { params })
        setDocs(res.data)
        const docId = searchParams.get('doc')
        if (docId) {
          const target = res.data.find((d) => d.id === docId)
          if (target) selectDoc(target)
        }
      } finally { setLoading(false) }
    }
    init()
    fetchInvites()
    api.get<{ freelancer_id: string; freelancer_name: string | null; freelancer_email: string }[]>('/accountant/clients')
      .then((r) => setClients(r.data))
      .catch(() => {})
  }, [])

  // URL param değişince filtreleri güncelle
  useEffect(() => {
    setStatusFilter(searchParams.get('status') ?? '')
    setRiskyFilter(searchParams.get('risky') === 'true')
    setMonthFilter(searchParams.get('month') ?? '')
  }, [searchParams.get('status'), searchParams.get('risky'), searchParams.get('month')])

  useEffect(() => { fetchDocs() }, [statusFilter, riskyFilter, monthFilter, clientFilter])

  // URL'deki ?doc= değişince (bildirim tıklaması gibi) ilgili belgeyi seç
  useEffect(() => {
    const docId = searchParams.get('doc')
    if (!docId) return
    if (selectedRef.current?.id === docId) return
    const target = docs.find((d) => d.id === docId)
    if (target) selectDoc(target)
  }, [searchParams.get('doc')])

  useEffect(() => {
    const interval = setInterval(fetchDocs, 6000)
    return () => clearInterval(interval)
  }, [statusFilter, riskyFilter, monthFilter, clientFilter])

  const selectDoc = async (doc: Document) => {
    setSelected(doc)
    setEditMode(false)
    setOcrEditMode(false)
    setPreviewUrl(null)
    try {
      const res = await api.get<{ signed_url: string }>(`/accountant/documents/${doc.id}/preview-url`)
      setPreviewUrl(res.data.signed_url)
    } catch { /* sessiz */ }
  }

  const handleApprove = async () => {
    if (!selected) return
    const res = await api.put<Document>(`/accountant/documents/${selected.id}/approve`)
    setSelected(res.data)
    await fetchDocs()
  }

  const handleReject = async () => {
    if (!selected) return
    if (rejectForm.category === 'diger' && !rejectForm.reason.trim()) return
    const res = await api.put<Document>(`/accountant/documents/${selected.id}/reject`, rejectForm)
    setSelected(res.data)
    setRejectModal(false)
    setRejectForm({ category: 'eksik_bilgi', reason: '' })
    await fetchDocs()
  }

  const handleSetReviewing = async () => {
    if (!selected) return
    const res = await api.put<Document>(`/accountant/documents/${selected.id}/set-reviewing`)
    setSelected(res.data)
    await fetchDocs()
  }

  const handleSaveEntry = async () => {
    if (!selected?.accounting_entry) return
    await api.put(`/accountant/entries/${selected.accounting_entry.id}`, entryEdit)
    setEditMode(false)
    await fetchDocs()
  }

  const handleSaveOcr = async () => {
    if (!selected) return
    await api.put(`/accountant/documents/${selected.id}/ocr`, ocrEdit)
    setOcrEditMode(false)
    await fetchDocs()
  }

  const fetchManualEntries = async (freelancerId: string) => {
    try {
      const res = await api.get<ManualEntryOut[]>('/accountant/manual-entries', { params: { freelancer_id: freelancerId } })
      setManualEntries(res.data)
    } catch { /* sessiz */ }
  }

  const openManualModal = (preset: 'stopaj' | 'amortisman' | 'kdv_beyan' | 'manuel', freelancerId?: string) => {
    const doc = selected
    const fid = freelancerId ?? doc?.owner_id ?? null
    const period = doc ? doc.created_at.slice(0, 7) : new Date().toISOString().slice(0, 7)
    const total = doc?.ocr_data?.total_amount ?? 0
    setManualFreelancerId(fid)
    if (preset === 'stopaj') {
      setManualForm({
        entry_type: 'stopaj',
        debit_account: '360',
        credit_account: '100',
        amount: String(Math.round(total * 0.2 * 100) / 100),
        description: `Stopaj - ${doc?.file_name || ''}`,
        period,
        total_months: '',
      })
    } else if (preset === 'amortisman') {
      setManualForm({
        entry_type: 'amortisman',
        debit_account: '770',
        credit_account: '257',
        amount: String(total),
        description: `Amortisman - ${doc?.file_name || ''}`,
        period,
        total_months: '60',
      })
    } else if (preset === 'kdv_beyan') {
      setManualForm({
        entry_type: 'kdv_beyan',
        debit_account: '391',
        credit_account: '360',
        amount: '',
        description: `KDV Beyanı - ${period}`,
        period,
        total_months: '',
      })
    } else {
      setManualForm({
        entry_type: 'manuel',
        debit_account: '',
        credit_account: '',
        amount: '',
        description: '',
        period,
        total_months: '',
      })
    }
    if (fid) fetchManualEntries(fid)
    setManualModal(true)
  }

  const handleSaveManual = async () => {
    const fid = manualFreelancerId
    if (!fid || !manualForm.amount || !manualForm.description) return
    setManualSaving(true)
    try {
      const isDocBound = manualForm.entry_type !== 'kdv_beyan' && selected?.owner_id === fid
      await api.post('/accountant/manual-entries', {
        freelancer_id: fid,
        related_document_id: isDocBound ? selected!.id : null,
        entry_type: manualForm.entry_type,
        debit_account: manualForm.debit_account || null,
        credit_account: manualForm.credit_account || null,
        amount: Number(manualForm.amount),
        description: manualForm.description,
        period: manualForm.period,
        total_months: manualForm.entry_type === 'amortisman' && manualForm.total_months
          ? Number(manualForm.total_months) : null,
      })
      await fetchManualEntries(fid)
      setManualModal(false)
    } finally {
      setManualSaving(false)
    }
  }

  const handleDeleteManual = async (id: string) => {
    const fid = manualFreelancerId ?? selected?.owner_id
    if (!fid) return
    await api.delete(`/accountant/manual-entries/${id}`)
    fetchManualEntries(fid)
  }

  const canAct = selected && selected.status !== 'uploaded'


  const isImage = selected && ['png', 'jpg', 'jpeg'].includes(selected.file_type)

  const previewJsx = !previewUrl
    ? <p className="text-gray-400 text-sm">Yükleniyor...</p>
    : isImage
      ? <img src={previewUrl} alt={selected?.file_name} className="max-w-full max-h-full object-contain rounded-lg shadow" />
      : <iframe src={previewUrl} title={selected?.file_name} className="w-full h-full rounded-lg border-0" />

  return (
    <div className="h-screen bg-gray-50 flex flex-col overflow-hidden">
      <AppSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      {/* Fullscreen preview overlay */}
      {previewFullscreen && selected && (
        <div className="fixed inset-0 z-[60] bg-black flex flex-col">
          <div className="flex items-center justify-between px-4 py-3 bg-black/80">
            <p className="text-white text-sm font-medium truncate">{selected.file_name}</p>
            <button onClick={() => setPreviewFullscreen(false)}
              className="text-white hover:text-gray-300 text-2xl leading-none px-2">✕</button>
          </div>
          <div className="flex-1 flex items-center justify-center p-4 overflow-auto">
            {previewJsx}
          </div>
        </div>
      )}

      {/* Navbar */}
      <nav className="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-4 shrink-0">
        <button onClick={() => setSidebarOpen(true)} className="text-gray-400 hover:text-gray-700 p-1.5 rounded-lg hover:bg-gray-100">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <Logo />
        <div className="ml-auto flex items-center gap-2">
          <MessagesButton />
          <NotificationBell />
          <span className="text-sm text-gray-400 ml-1">{user?.full_name || user?.email}</span>
        </div>
      </nav>

      {/* Davet Banner */}
      {pendingInvites.length > 0 && (
        <div className="bg-zinc-50 border-b border-zinc-200 px-4 py-2.5 shrink-0 space-y-1.5">
          {pendingInvites.map((inv) => (
            <div key={inv.id} className="flex items-center justify-between">
              <p className="text-sm text-zinc-800">
                <span className="font-medium">Yeni müşteri daveti</span> ·{' '}
                {new Date(inv.invited_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' })}
              </p>
              <div className="flex gap-2">
                <button onClick={async () => { await acceptInvite(inv.id); fetchInvites(); fetchDocs() }}
                  className="text-xs bg-green-600 text-white px-3 py-1.5 rounded-lg hover:bg-green-700 font-medium">
                  Kabul Et
                </button>
                <button onClick={async () => { await rejectInvite(inv.id); fetchInvites() }}
                  className="text-xs bg-white text-red-600 border border-red-200 px-3 py-1.5 rounded-lg hover:bg-red-50 font-medium">
                  Reddet
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-1 overflow-hidden">
        {/* Belge Listesi — kapatılabilir */}
        {listCollapsed ? (
          <div className="w-8 shrink-0 border-r border-gray-200 bg-white flex flex-col items-center pt-3">
            <button onClick={() => setListCollapsed(false)}
              title="Listeyi Aç"
              className="text-gray-400 hover:text-zinc-700 p-1 rounded">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
              </svg>
            </button>
          </div>
        ) : (
          <div className="w-64 shrink-0 border-r border-gray-200 bg-white flex flex-col">
            <div className="p-3 border-b border-gray-100 flex flex-col gap-2">
              <div className="flex items-center gap-2">
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}
                className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none">
                <option value="">Tüm Durumlar</option>
                {Object.entries(STATUS_META).map(([v, { label }]) => <option key={v} value={v}>{label}</option>)}
              </select>
              <button onClick={() => setListCollapsed(true)}
                title="Listeyi Kapat"
                className="text-gray-400 hover:text-zinc-700 p-1.5 rounded hover:bg-gray-50">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
                </svg>
              </button>
              </div>
              <select
                value={monthFilter}
                onChange={(e) => setMonthFilter(e.target.value)}
                className="w-full text-xs border border-gray-200 rounded-lg px-2 py-1.5 focus:outline-none text-gray-700"
              >
                <option value="">Tüm Aylar</option>
                {availableMonths.map((ym) => {
                  const [y, m] = ym.split('-')
                  const label = new Date(Number(y), Number(m) - 1).toLocaleDateString('tr-TR', { month: 'long', year: 'numeric' })
                  return <option key={ym} value={ym}>{label}</option>
                })}
              </select>
              {clients.length > 0 && (
                <select
                  value={clientFilter}
                  onChange={(e) => setClientFilter(e.target.value)}
                  className="w-full text-xs border border-gray-200 rounded-lg px-2 py-1.5 focus:outline-none text-gray-700"
                >
                  <option value="">Tüm Müşteriler</option>
                  {clients.map((c) => (
                    <option key={c.freelancer_id} value={c.freelancer_id}>
                      {c.freelancer_name || c.freelancer_email}
                    </option>
                  ))}
                </select>
              )}
              <button
                onClick={() => setRiskyFilter(v => !v)}
                className={`text-xs px-3 py-1.5 rounded-lg font-medium border transition-colors ${
                  riskyFilter
                    ? 'bg-orange-100 text-orange-700 border-orange-200'
                    : 'bg-white text-gray-500 border-gray-200 hover:bg-orange-50'
                }`}>
                {riskyFilter ? 'Yalnız Riskli' : 'Riskli Belgeler'}
              </button>
              {clientFilter && (
                <button
                  onClick={() => openManualModal('kdv_beyan', clientFilter)}
                  className="text-xs px-3 py-1.5 rounded-lg font-medium border border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 transition-colors">
                  + KDV Beyanı Ekle
                </button>
              )}
            </div>
            <div className="flex-1 overflow-y-auto divide-y divide-gray-100">
              {loading ? <p className="text-center text-sm text-gray-400 p-6">Yükleniyor...</p>
                : docs.length === 0 ? <p className="text-center text-sm text-gray-400 p-6">Belge yok</p>
                : docs.map((doc) => (
                  <button key={doc.id} onClick={() => selectDoc(doc)}
                    className={`w-full text-left px-4 py-3 hover:bg-zinc-50 transition-colors ${selected?.id === doc.id ? 'bg-zinc-50 border-l-2 border-zinc-700' : ''}`}>
                    <p className="text-sm font-medium text-gray-800 truncate">{doc.file_name}</p>
                    <p className="text-xs text-gray-400 mt-0.5 truncate">{doc.owner_name || doc.owner_email}</p>
                    <div className="flex items-center gap-2 mt-1.5">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${STATUS_META[doc.status]?.color}`}>
                        {STATUS_META[doc.status]?.label}
                      </span>
                      {doc.risk_flags && doc.risk_flags.length > 0 && (
                        <span className="inline-flex items-center gap-0.5 text-xs text-orange-500 font-medium"><svg className="w-3 h-3" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" /></svg>{doc.risk_flags.length}</span>
                      )}
                    </div>
                  </button>
                ))}
            </div>
          </div>
        )}

        {/* Ana Alan */}
        {!selected ? (
          <div className="flex-1 flex items-center justify-center text-gray-400 text-sm">
            Soldaki listeden bir belge seçin
          </div>
        ) : (
          <div ref={mainRef} className="flex-1 overflow-hidden flex flex-col">
            {/* Split View */}
            <div className="flex overflow-hidden" style={{ height: `${100 - bottomPct}%` }}>
              {/* Sol: Belge Önizleme */}
              <div className="w-[45%] border-r border-gray-200 bg-gray-100 flex flex-col overflow-hidden">
                <div className="bg-white border-b border-gray-200 px-4 py-2.5 shrink-0 flex items-center justify-between">
                  <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Belge Önizleme</p>
                  <button onClick={() => setPreviewFullscreen(true)}
                    title="Tam Ekran"
                    className="text-gray-400 hover:text-zinc-700 p-1 rounded hover:bg-gray-100">
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round"
                        d="M4 8V6a2 2 0 012-2h2M4 16v2a2 2 0 002 2h2M16 4h2a2 2 0 012 2v2M16 20h2a2 2 0 002-2v-2" />
                    </svg>
                  </button>
                </div>
                <div className="flex-1 overflow-auto flex items-center justify-center p-4">
                  {previewJsx}
                </div>
              </div>

              {/* Sağ: OCR + Fiş + Aksiyonlar */}
              <div className="flex-1 flex flex-col overflow-hidden">
                {/* Yapışık başlık + aksiyon butonları */}
                <div className="shrink-0 border-b border-gray-200 bg-white px-5 py-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h2 className="font-bold text-gray-800 truncate">{selected.file_name}</h2>
                      <p className="text-xs text-gray-400 mt-0.5">
                        {selected.owner_name || selected.owner_email} ·{' '}
                        {new Date(selected.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0 flex-wrap justify-end">
                      <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${STATUS_META[selected.status]?.color}`}>
                        {STATUS_META[selected.status]?.label}
                      </span>
                      {canAct && !editMode && !ocrEditMode && (
                        <>
                          {selected.status !== 'approved' && (
                            <button onClick={handleApprove}
                              className="text-xs bg-green-600 text-white px-3 py-1.5 rounded-lg font-medium hover:bg-green-700">
                              Onayla
                            </button>
                          )}
                          {selected.status !== 'rejected' && (
                            <button onClick={() => setRejectModal(true)}
                              className="text-xs bg-red-50 text-red-600 border border-red-200 px-3 py-1.5 rounded-lg font-medium hover:bg-red-100">
                              Reddet
                            </button>
                          )}
                          {(selected.status === 'approved' || selected.status === 'rejected') && (
                            <button onClick={handleSetReviewing}
                              className="text-xs bg-zinc-100 text-zinc-700 border border-zinc-200 px-3 py-1.5 rounded-lg font-medium hover:bg-zinc-200">
                              Düzenlemeye Al
                            </button>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex-1 overflow-y-auto p-5 space-y-4">

                  {/* Risk */}
                  {selected.risk_flags && selected.risk_flags.length > 0 && (
                    <div className="bg-orange-50 border border-orange-200 rounded-xl p-3">
                      <div className="flex items-center justify-between mb-1.5">
                        <p className="text-xs font-semibold text-orange-700 flex items-center gap-1"><svg className="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" /></svg>Risk Uyarıları</p>
                        <button
                          onClick={() => setRiskModal(true)}
                          className="text-xs text-orange-600 hover:underline">
                          Detay
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {selected.risk_flags.map((f) => (
                          <button
                            key={f}
                            onClick={() => setRiskModal(true)}
                            className="text-xs bg-orange-100 text-orange-700 px-2 py-0.5 rounded-full font-medium hover:bg-orange-200 transition-colors">
                            {RISK_META[f] || f}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Belge Kategorisi */}
                  {selected.doc_category && (
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-gray-400">Kategori:</span>
                      <span className="text-xs font-medium bg-zinc-50 text-zinc-700 px-2.5 py-0.5 rounded-full">
                        {DOC_CATEGORY_LABELS[selected.doc_category] || selected.doc_category}
                      </span>
                    </div>
                  )}

                  {/* Stopaj bilgilendirme — onayda otomatik oluşur */}
                  {selected.doc_category === 'kira' && selected.status !== 'rejected' && (
                    <div className="bg-amber-50 border border-amber-200 rounded-xl p-3">
                      <p className="text-xs font-semibold text-amber-700">Kira Stopajı</p>
                      <p className="text-xs text-gray-500 mt-0.5">
                        Belge onaylandığında %20 stopaj fişi otomatik oluşturulacak.
                      </p>
                    </div>
                  )}

                  {/* Gelir belgesi bilgilendirme */}
                  {selected.doc_category === 'gelir_belgesi' && selected.status !== 'rejected' && (
                    <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-3 space-y-1.5">
                      <p className="text-xs font-semibold text-emerald-700">Gelir Belgesi (SMM)</p>
                      <p className="text-xs text-gray-600">
                        Müşteri firma GVK 94. madde kapsamında <strong>%20 stopaj</strong> kesip vergi dairesine yatırır.
                        Freelancer net tutarın <strong>%80'ini + KDV'yi</strong> tahsil eder.
                      </p>
                      {selected.accounting_entry?.stopaj_amount ? (
                        <p className="text-xs text-emerald-700 font-medium">
                          {selected.ocr_data?.stopaj_amount != null ? 'Belgeden okunan' : 'Otomatik hesaplanan'} stopaj:{' '}
                          ₺{Number(selected.accounting_entry.stopaj_amount).toLocaleString('tr-TR')}
                          {' '}→ 360 Ödenecek Vergi hesabına yazıldı.
                        </p>
                      ) : (
                        <p className="text-xs text-orange-600">Stopaj tutarı hesaplanamadı — OCR'dan net tutar okunamadı.</p>
                      )}
                    </div>
                  )}

                  {/* Amortisman önerisi */}
                  {selected.doc_category === 'ekipman' && selected.status !== 'rejected' &&
                   (selected.ocr_data?.total_amount ?? 0) > 6900 && (
                    <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 flex items-center justify-between">
                      <div>
                        <p className="text-xs font-semibold text-amber-700">Amortisman Planı Oluştur</p>
                        <p className="text-xs text-gray-500 mt-0.5">
                          Ekipman tutarı ₺6.900 üzeri — amortisman gideri oluşturulabilir.
                        </p>
                      </div>
                      <button onClick={() => openManualModal('amortisman')}
                        className="text-xs bg-zinc-900 text-white px-3 py-1.5 rounded-lg hover:bg-zinc-800 font-medium shrink-0 ml-3">
                        Plan Oluştur
                      </button>
                    </div>
                  )}

                  {/* OCR — salt okunur */}
                  {selected.ocr_data && (
                    <div className="bg-white rounded-xl border border-gray-200 p-4">
                      <div className="flex justify-between items-center mb-3">
                        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">OCR Sonuçları</p>
                      </div>

                      {(
                        <div className="grid grid-cols-2 gap-2.5 text-sm">
                          {[
                            ['Firma',    selected.ocr_data.company_name],
                            ['Belge No', selected.ocr_data.doc_number],
                            ['Tarih',    selected.ocr_data.doc_date],
                            ['Net Tutar', selected.ocr_data.net_amount ? `₺${Number(selected.ocr_data.net_amount).toLocaleString('tr-TR')}` : '—'],
                            ['KDV Oranı', Array.isArray(selected.ocr_data.vat_rate)
                              ? selected.ocr_data.vat_rate.map((r: any) => `%${Math.round(Number(r) * 100)}`).join(' + ')
                              : selected.ocr_data.vat_rate != null ? `%${(selected.ocr_data.vat_rate * 100).toFixed(0)}` : '—'],
                            ...(selected.ocr_data.stopaj_amount != null && selected.ocr_data.net_amount
                              ? [['Stopaj Oranı', `%${Math.round((selected.ocr_data.stopaj_amount / selected.ocr_data.net_amount) * 100)}`]]
                              : []),
                            ['Toplam',   selected.ocr_data.total_amount ? `₺${Number(selected.ocr_data.total_amount).toLocaleString('tr-TR')}` : '—'],
                            ['Güven',    selected.confidence_score ? `%${Math.round(selected.confidence_score * 100)}` : '—'],
                          ].map(([label, value]) => (
                            <div key={label}>
                              <p className="text-gray-400 text-xs">{label}</p>
                              <p className="font-medium mt-0.5 text-sm text-gray-800">{value || '—'}</p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Fiş */}
                  {selected.accounting_entry && (
                    <div className="bg-white rounded-xl border border-gray-200 p-4">
                      <div className="flex justify-between items-center mb-3">
                        <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Muhasebe Fişi</p>
                        {canAct && (
                          <button onClick={() => {
                            setEntryEdit({
                              entry_type:    selected.accounting_entry!.entry_type,
                              account_code:  selected.accounting_entry!.account_code || '',
                              amount:        selected.accounting_entry!.amount || 0,
                              vat_amount:    selected.accounting_entry!.vat_amount || 0,
                              stopaj_amount: selected.accounting_entry!.stopaj_amount ?? undefined,
                              is_foreign:    selected.accounting_entry!.is_foreign ?? false,
                            })
                            setEditMode(!editMode)
                          }} className="text-xs text-zinc-700 hover:underline">
                            {editMode ? 'İptal' : 'Düzenle'}
                          </button>
                        )}
                      </div>
                      {editMode ? (
                        <div className="space-y-3">
                          <div className="grid grid-cols-2 gap-3">
                            {[
                              { label: 'Tür', key: 'entry_type', type: 'select', options: [['income', 'Gelir'], ['expense', 'Gider']] },
                              { label: 'Hesap Kodu', key: 'account_code', type: 'text' },
                              { label: 'Net Tutar (₺)', key: 'amount', type: 'number' },
                              { label: 'KDV Tutarı (₺)', key: 'vat_amount', type: 'number' },
                              ...(entryEdit.entry_type === 'income'
                                ? [{ label: 'Stopaj (₺)', key: 'stopaj_amount', type: 'number' }]
                                : []),
                            ].map(({ label, key, type, options }) => (
                              <div key={key}>
                                <label className="text-xs text-gray-500 mb-1 block">{label}</label>
                                {type === 'select' ? (
                                  <select value={(entryEdit as any)[key] || ''} onChange={(e) => setEntryEdit({ ...entryEdit, [key]: e.target.value })}
                                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2">
                                    {options!.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                                  </select>
                                ) : (
                                  <input type={type} value={(entryEdit as any)[key] || ''}
                                    onChange={(e) => setEntryEdit({ ...entryEdit, [key]: type === 'number' ? Number(e.target.value) : e.target.value })}
                                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
                                )}
                              </div>
                            ))}
                          </div>
                          {entryEdit.entry_type === 'income' && (
                            <label className="flex items-center gap-2 cursor-pointer select-none">
                              <input
                                type="checkbox"
                                checked={!!entryEdit.is_foreign}
                                onChange={(e) => setEntryEdit({ ...entryEdit, is_foreign: e.target.checked })}
                                className="w-4 h-4 rounded accent-blue-600"
                              />
                              <span className="text-sm text-gray-700">Yurtdışı kazanç istisnası (%50 muaf — GVK Md.89/14)</span>
                            </label>
                          )}
                          <button onClick={handleSaveEntry}
                            className="w-full bg-zinc-900 text-white py-2 rounded-lg text-sm font-medium hover:bg-zinc-800">
                            Kaydet
                          </button>
                        </div>
                      ) : (
                        <EntryDisplay entry={selected.accounting_entry} ocrData={selected.ocr_data} />
                      )}
                    </div>
                  )}

                  {/* Manuel Fiş */}
                  <div className="pt-1">
                    <button onClick={() => openManualModal('manuel')}
                      className="w-full text-xs text-zinc-700 border border-zinc-200 py-2 rounded-lg hover:bg-zinc-50 font-medium">
                      + Manuel Fiş Ekle (Stopaj / Amortisman / Düzeltme)
                    </button>
                  </div>

                </div>
              </div>
            </div>

            {/* Yeniden boyutlandırma tutacağı */}
            <div
              className="h-2 bg-gray-100 hover:bg-zinc-100 cursor-row-resize border-t border-b border-gray-200 flex items-center justify-center shrink-0 transition-colors"
              onMouseDown={() => { dragging.current = true }}
            >
              <div className="w-10 h-0.5 bg-gray-300 rounded-full" />
            </div>

            {/* Yorumlar */}
            <div className="bg-white flex flex-col overflow-hidden" style={{ height: `${bottomPct}%` }}>
              <div className="flex-1 overflow-hidden p-4">
                <MessageThread documentId={selected.id} />
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Red Modal */}
      {rejectModal && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl w-full max-w-md p-6">
            <h3 className="text-base font-semibold text-gray-800 mb-4">Belgeyi Reddet</h3>
            <div className="space-y-3">
              <div>
                <label className="text-sm text-gray-600 mb-1 block">Red Kategorisi</label>
                <select
                  value={rejectForm.category}
                  onChange={(e) => setRejectForm({ category: e.target.value, reason: '' })}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm"
                >
                  {REJECTION_CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
                </select>
              </div>
              {rejectForm.category === 'diger' && (
                <div>
                  <label className="text-sm text-gray-600 mb-1 block">Açıklama <span className="text-red-500">*</span></label>
                  <textarea
                    value={rejectForm.reason}
                    onChange={(e) => setRejectForm({ ...rejectForm, reason: e.target.value })}
                    placeholder="Red nedenini açıklayın..."
                    rows={3}
                    className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-red-300"
                  />
                </div>
              )}
            </div>
            <div className="flex gap-3 mt-4">
              <button onClick={() => setRejectModal(false)}
                className="flex-1 border border-gray-200 text-gray-600 py-2 rounded-lg text-sm hover:bg-gray-50">İptal</button>
              <button
                onClick={handleReject}
                disabled={rejectForm.category === 'diger' && !rejectForm.reason.trim()}
                className="flex-1 bg-red-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-red-700 disabled:opacity-50"
              >Reddet</button>
            </div>
          </div>
        </div>
      )}
      {/* Manuel Fiş Modal */}
      {manualModal && selected && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-gray-800">Manuel Fiş Ekle</h3>
              <button onClick={() => setManualModal(false)} className="text-gray-400 hover:text-gray-600 text-xl leading-none">✕</button>
            </div>

            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs text-gray-500 mb-1 block">Tür</label>
                  <select value={manualForm.entry_type}
                    onChange={(e) => {
                      const preset = ENTRY_PRESETS[e.target.value]
                      setManualForm({
                        ...manualForm,
                        entry_type: e.target.value,
                        debit_account: preset?.debit ?? '',
                        credit_account: preset?.credit ?? '',
                      })
                    }}
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2">
                    <option value="stopaj">Stopaj</option>
                    <option value="amortisman">Amortisman</option>
                    <option value="manuel">Manuel</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs text-gray-500 mb-1 block">Dönem (YYYY-AA)</label>
                  <input type="month" value={manualForm.period}
                    onChange={(e) => setManualForm({ ...manualForm, period: e.target.value })}
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="text-xs text-gray-500 mb-1 block">Borç Hesabı</label>
                  <input type="text" placeholder="örn. 360" value={manualForm.debit_account}
                    onChange={(e) => setManualForm({ ...manualForm, debit_account: e.target.value })}
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="text-xs text-gray-500 mb-1 block">Alacak Hesabı</label>
                  <input type="text" placeholder="örn. 100" value={manualForm.credit_account}
                    onChange={(e) => setManualForm({ ...manualForm, credit_account: e.target.value })}
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
                </div>
                <div>
                  <label className="text-xs text-gray-500 mb-1 block">Tutar (₺)</label>
                  <input type="number" value={manualForm.amount}
                    onChange={(e) => setManualForm({ ...manualForm, amount: e.target.value })}
                    className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
                </div>
                {manualForm.entry_type === 'amortisman' && (
                  <div>
                    <label className="text-xs text-gray-500 mb-1 block">Toplam Ay</label>
                    <input type="number" placeholder="60" value={manualForm.total_months}
                      onChange={(e) => setManualForm({ ...manualForm, total_months: e.target.value })}
                      className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
                  </div>
                )}
              </div>
              <div>
                <label className="text-xs text-gray-500 mb-1 block">Açıklama</label>
                <input type="text" value={manualForm.description}
                  onChange={(e) => setManualForm({ ...manualForm, description: e.target.value })}
                  className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2" />
              </div>
            </div>

            {/* Mevcut manuel fişler */}
            {manualEntries.length > 0 && (
              <div className="mt-4">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">Bu Müşterinin Manuel Fişleri</p>
                <div className="space-y-1.5 max-h-40 overflow-y-auto">
                  {manualEntries.map((e) => (
                    <div key={e.id} className="flex items-center justify-between bg-gray-50 rounded-lg px-3 py-2">
                      <div>
                        <span className="text-xs font-medium text-gray-700">{ENTRY_TYPE_LABELS[e.entry_type] || e.entry_type}</span>
                        <span className="text-xs text-gray-400 ml-2">{e.period}</span>
                        <span className="text-xs text-gray-600 ml-2">₺{e.amount.toLocaleString('tr-TR')}</span>
                        {e.total_months && (
                          <span className="text-xs text-gray-400 ml-1">({e.month_index}/{e.total_months})</span>
                        )}
                        <p className="text-xs text-gray-400 truncate max-w-[200px]">{e.description}</p>
                      </div>
                      <button onClick={() => handleDeleteManual(e.id)}
                        className="text-xs text-red-400 hover:text-red-600 ml-2 shrink-0">Sil</button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex gap-3 mt-4">
              <button onClick={() => setManualModal(false)}
                className="flex-1 border border-gray-200 text-gray-600 py-2 rounded-lg text-sm hover:bg-gray-50">İptal</button>
              <button onClick={handleSaveManual} disabled={manualSaving || !manualForm.amount || !manualForm.description}
                className="flex-1 bg-zinc-900 text-white py-2 rounded-lg text-sm font-medium hover:bg-zinc-800 disabled:opacity-50">
                {manualSaving ? 'Kaydediliyor...' : manualForm.entry_type === 'amortisman' && Number(manualForm.total_months) > 1
                  ? `${manualForm.total_months} Aylık Plan Oluştur` : 'Kaydet'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Risk Detay Modal */}
      {riskModal && selected?.risk_flags && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-gray-800">Risk Detayları</h3>
              <button onClick={() => setRiskModal(false)} className="text-gray-400 hover:text-gray-600 text-xl leading-none">✕</button>
            </div>
            <div className="space-y-3">
              {selected.risk_flags.map((flag) => {
                const info = RISK_DETAIL[flag]
                return (
                  <div key={flag} className="bg-orange-50 border border-orange-100 rounded-xl p-3.5">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-sm font-semibold text-orange-700">{info?.title || RISK_META[flag] || flag}</span>
                    </div>
                    <p className="text-xs text-gray-600 leading-relaxed">{info?.desc || 'Risk açıklaması bulunamadı.'}</p>
                    {info?.action && (
                      <p className="text-xs text-orange-700 font-medium mt-1.5">💡 {info.action}</p>
                    )}
                  </div>
                )
              })}
            </div>
            <button onClick={() => setRiskModal(false)}
              className="w-full mt-4 border border-gray-200 text-gray-600 py-2 rounded-lg text-sm hover:bg-gray-50">
              Kapat
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
