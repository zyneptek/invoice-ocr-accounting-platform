import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useDropzone } from 'react-dropzone'
import { uploadDocuments, getDocuments, reuploadDocument } from '../services/api'
import type { DocumentOut } from '../services/api'
import api from '../services/api'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import MessageThread from '../components/MessageThread'
import NotificationBell from '../components/NotificationBell'
import MessagesButton from '../components/MessagesButton'

const STATUS_META: Record<string, { label: string; color: string }> = {
  uploaded:  { label: 'Yüklendi',   color: 'bg-zinc-100 text-zinc-600'        },
  processed: { label: 'İşlendi',    color: 'bg-blue-100 text-blue-700'        },
  approved:  { label: 'Onaylandı',  color: 'bg-emerald-100 text-emerald-700'  },
  rejected:  { label: 'Reddedildi', color: 'bg-red-100 text-red-700'          },
}

const RISK_META: Record<string, string> = {
  duplicate: 'Mükerrer', low_confidence: 'Düşük Güven',
  amount_anomaly: 'Tutar Anomalisi', old_document: 'Eski Belge',
  vat_mismatch: 'KDV Tutarsızlığı', irrelevant_document: 'Alakasız Belge',
  stopaj_missing: 'Stopaj Eksik', smm_sequence_gap: 'SMM Sıra Boşluğu',
  quarterly_income_spike: 'Gelir Artışı', wrong_recipient: 'Yanlış Alıcı/Veren',
}

const RISK_DETAIL: Record<string, { title: string; desc: string; action: string }> = {
  duplicate: {
    title: 'Mükerrer Belge',
    desc: 'Aynı belge numarası ve tarihe sahip başka bir belge daha önce yüklenmiş. Aynı fatura iki kez gönderilmiş olabilir.',
    action: 'Eğer bu belgeyi yanlışlıkla tekrar yüklediyseniz silebilirsiniz. Farklı bir belge ise muhasebecinin incelemesini bekleyebilirsiniz.',
  },
  low_confidence: {
    title: 'Düşük OCR Güveni',
    desc: 'Belgedeki metin %70\'in altında güvenle okunabildi. Bazı bilgiler hatalı veya eksik olabilir.',
    action: 'Belgenin orijinalinin net ve okunaklı olduğundan emin olun. Gerekirse daha yüksek kaliteli bir tarama yükleyebilirsiniz.',
  },
  amount_anomaly: {
    title: 'Olağandışı Tutar',
    desc: 'Bu belgedeki tutar, son 90 günde yüklediğiniz belgelerin ortalamasının çok üzerinde.',
    action: 'Tutar doğruysa herhangi bir işlem yapmanıza gerek yok. Yanlışsa belgeyi silerek doğru olanı yükleyebilirsiniz.',
  },
  old_document: {
    title: 'Eski Tarihli Belge',
    desc: 'Bu belgede görünen tarih 2 yıldan daha önceye ait. Geçmiş döneme ait bir belge yüklenmiş olabilir.',
    action: 'Belge doğru döneme aitse herhangi bir işlem yapmanıza gerek yok, muhasebeci inceleyecektir.',
  },
  vat_mismatch: {
    title: 'KDV Tutarsızlığı',
    desc: 'Belgede görünen KDV tutarı, net tutar ve oran hesabıyla uyuşmuyor. Belgede veya OCR okumasında bir hata olabilir.',
    action: 'Orijinal belgeyi kontrol edin. Belgedeki rakamlar doğruysa muhasebecinin incelemesini bekleyebilirsiniz.',
  },
  irrelevant_document: {
    title: 'Alakasız Belge',
    desc: 'Belge başarıyla okundu ancak fatura numarası, net tutar gibi alanlar çıkarılamadı. Yüklediğiniz belge fatura olmayabilir.',
    action: 'Kira sözleşmesi, dekont gibi farklı bir belge yüklediyseniz muhasebecinin incelemesini bekleyebilirsiniz. Yanlışlıkla yüklediyseniz silebilirsiniz.',
  },
  stopaj_missing: {
    title: 'Stopaj Kesintisi Görünmüyor',
    desc: 'Bu gelir belgesinde (SMM) %20 stopaj kesintisi yapılmamış görünüyor. Müşteri firma GVK 94. madde kapsamında stopaj kesmek zorundadır.',
    action: 'Müşteri firmayla teyit edin. Stopaj kesilmediyse muhasebecinizdeki fişin düzeltilmesi gerekebilir.',
  },
  smm_sequence_gap: {
    title: 'SMM Sıra Numarası Boşluğu',
    desc: 'Bu makbuzun bir önceki sıra numarasına sahip belge sistemde bulunamadı. SMM numaraları kesintisiz olmalıdır.',
    action: 'Eksik numaralı makbuzu kontrol edin ve gerekirse muhasebecinizie bildirin.',
  },
  quarterly_income_spike: {
    title: 'Çeyreklik Gelir Artışı',
    desc: 'Bu çeyrekteki toplam geliriniz önceki çeyreğin 2 katını aşıyor. Geçici vergi yüküne etkisi olabilir.',
    action: 'Muhasebecinizie danışarak geçici vergi karşılığı ayırmanız önerilir.',
  },
  wrong_recipient: {
    title: 'Yanlış Alıcı / Düzenleyen',
    desc: 'Belgede geçen isim veya vergi numarası profilinizdekiyle eşleşmiyor. Başka birine ait bir belge yüklenmiş olabilir.',
    action: 'Belgeyi kontrol edin. Yanlış yüklediyseniz silip doğru belgeyi yükleyebilirsiniz.',
  },
}

interface DocDetail extends DocumentOut {
  signed_url?: string
  ocr_data?: Record<string, any>
}

export default function Documents() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [sidebarOpen, setSidebarOpen]     = useState(false)
  const [listCollapsed, setListCollapsed] = useState(false)
  const [previewFullscreen, setPreviewFullscreen] = useState(false)
  const [allDocs, setAllDocs]             = useState<DocumentOut[]>([])
  const [availableMonths, setAvailableMonths] = useState<string[]>([])
  const [statusFilter, setStatusFilter]   = useState(searchParams.get('status') ?? '')
  const [monthFilter, setMonthFilter]     = useState('')
  const [selected, setSelected]           = useState<DocDetail | null>(null)
  const [pending, setPending]             = useState<File[]>([])
  const [uploading, setUploading]         = useState(false)
  const [reuploading, setReuploading]     = useState(false)
  const [deleting, setDeleting]           = useState(false)
  const [deleteConfirm, setDeleteConfirm] = useState<string | null>(null)
  const [error, setError]                 = useState('')
  const [riskModal, setRiskModal]         = useState(false)
  const reuploadInputRef = useRef<HTMLInputElement>(null)

  // Resizable bottom panel
  const [bottomPct, setBottomPct] = useState(30)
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

  const selectedRef = useRef<DocDetail | null>(null)
  selectedRef.current = selected

  const docs = allDocs

  const fetchDocs = async () => {
    try {
      const params: Record<string, string> = {}
      if (statusFilter) params.status = statusFilter
      if (monthFilter)  params.month  = monthFilter
      const res = await api.get<DocumentOut[]>('/documents', { params })
      setAllDocs(res.data)
      if (!monthFilter) {
        setAvailableMonths(
          Array.from(new Set(res.data.map((d) => (d.ocr_data?.doc_date ?? d.created_at).slice(0, 7))))
            .sort((a, b) => b.localeCompare(a))
        )
      }
      const cur = selectedRef.current
      if (cur) {
        const updated = res.data.find((d) => d.id === cur.id)
        if (updated && updated.status !== cur.status) {
          setSelected((prev) => prev ? { ...prev, ...updated } : prev)
        }
      }
    } catch { /* sessiz */ }
  }

  useEffect(() => {
    const init = async () => {
      try {
        const params: Record<string, string> = {}
        if (statusFilter) params.status = statusFilter
        const res = await api.get<DocumentOut[]>('/documents', { params })
        setAllDocs(res.data)
        const docId = searchParams.get('doc')
        if (docId) {
          const target = res.data.find((d) => d.id === docId)
          if (target) selectDoc(target)
        }
      } catch { /* sessiz */ }
    }
    init()
    const iv = setInterval(fetchDocs, 5000)
    return () => clearInterval(iv)
  }, [])

  useEffect(() => { fetchDocs() }, [statusFilter, monthFilter])

  // URL'deki ?doc= değişince (bildirim tıklaması gibi) ilgili belgeyi seç
  useEffect(() => {
    const docId = searchParams.get('doc')
    if (!docId) return
    if (selectedRef.current?.id === docId) return
    const target = allDocs.find((d) => d.id === docId)
    if (target) selectDoc(target)
  }, [searchParams.get('doc')])

  const handleFilterChange = (val: string) => {
    setStatusFilter(val)
    if (val) setSearchParams({ status: val })
    else setSearchParams({})
    setSelected(null)
  }

  const selectDoc = async (doc: DocumentOut) => {
    setSelected(doc)
    try {
      const res = await api.get<DocDetail>(`/documents/${doc.id}`)
      setSelected(res.data)
    } catch { /* sessiz */ }
  }

  const onDrop = useCallback((accepted: File[]) => {
    setError('')
    if (accepted.length + pending.length > 20) { setError('Maks. 20 dosya'); return }
    setPending((prev) => [...prev, ...accepted])
  }, [pending])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/pdf': [],
      'image/png': [],
      'image/jpeg': [],
      'image/jpg': [],
      'application/zip': ['.zip'],
    },
    maxSize: 50 * 1024 * 1024,
    onDropRejected: (r) => setError(r.map((x) => `${x.file.name}: ${x.errors[0].message}`).join(' | ')),
  })

  const handleUpload = async () => {
    if (!pending.length) return
    setUploading(true)
    setError('')
    try {
      await uploadDocuments(pending)
      setPending([])
      await fetchDocs()
    } catch (e: any) {
      setError(e.response?.data?.detail ?? 'Yükleme başarısız')
    } finally {
      setUploading(false)
    }
  }

  const handleReupload = async (file: File) => {
    if (!selected) return
    setReuploading(true)
    try {
      const res = await reuploadDocument(selected.id, file)
      await fetchDocs()
      selectDoc(res.data)
    } finally {
      setReuploading(false)
      if (reuploadInputRef.current) reuploadInputRef.current.value = ''
    }
  }

  const isImage = selected && ['png', 'jpg', 'jpeg'].includes(selected.file_type)

  const previewJsx = !selected?.signed_url
    ? <p className="text-gray-400 text-sm">Yükleniyor...</p>
    : isImage
      ? <img src={selected.signed_url} alt={selected.file_name} className="max-w-full max-h-full object-contain rounded-lg shadow" />
      : <iframe src={selected.signed_url} title={selected.file_name} className="w-full h-full rounded-lg border-0" />

  return (
    <div className="h-screen bg-gray-50 flex flex-col overflow-hidden">
      <AppSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      {/* Fullscreen overlay */}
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

      <nav className="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-4 shrink-0">
        <button onClick={() => setSidebarOpen(true)} className="text-gray-400 hover:text-gray-700 p-1.5 rounded-lg hover:bg-gray-100">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <Logo />
        <span className="text-sm text-gray-500 ml-1">/ Belgelerim</span>
        <div className="ml-auto flex items-center gap-2">
          <MessagesButton />
          <NotificationBell />
        </div>
      </nav>

      <div className="flex flex-1 overflow-hidden">
        {/* Sol panel — kapatılabilir */}
        {listCollapsed ? (
          <div className="w-8 shrink-0 border-r border-gray-200 bg-white flex flex-col items-center pt-3">
            <button onClick={() => setListCollapsed(false)} title="Listeyi Aç"
              className="text-gray-400 hover:text-zinc-700 p-1 rounded">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
              </svg>
            </button>
          </div>
        ) : (
          <div className="w-64 shrink-0 border-r border-gray-200 bg-white flex flex-col">
            {/* Dropzone */}
            <div className="p-3 border-b border-gray-100">
              <div {...getRootProps()}
                className={`border-2 border-dashed rounded-xl p-4 text-center cursor-pointer transition-colors ${isDragActive ? 'border-zinc-200 bg-zinc-50' : 'border-gray-200 hover:border-zinc-200'}`}>
                <input {...getInputProps()} />
                <p className="text-xs text-gray-500">{isDragActive ? 'Bırakın...' : '+ Belge Ekle'}</p>
                <p className="text-xs text-gray-400">PDF, PNG, JPG, ZIP · 10 MB</p>
              </div>
              {pending.length > 0 && (
                <>
                  <div className="mt-2 space-y-1 max-h-24 overflow-y-auto">
                    {pending.map((f, i) => (
                      <div key={i} className="flex justify-between items-center text-xs text-gray-600 bg-gray-50 px-2 py-1 rounded">
                        <span className="truncate flex-1">{f.name}</span>
                        <button onClick={() => setPending((p) => p.filter((_, j) => j !== i))}
                          className="text-gray-300 hover:text-red-400 ml-1">×</button>
                      </div>
                    ))}
                  </div>
                  <button onClick={handleUpload} disabled={uploading}
                    className="mt-2 w-full bg-zinc-900 text-white py-1.5 rounded-lg text-xs font-medium hover:bg-zinc-800 disabled:opacity-50">
                    {uploading ? 'Yükleniyor...' : `Yükle (${pending.length})`}
                  </button>
                </>
              )}
              {error && <p className="text-xs text-red-600 mt-1">{error}</p>}
            </div>

            {/* Filtre + kapat butonu */}
            <div className="px-3 py-2 border-b border-gray-100 flex flex-col gap-1.5">
              <div className="flex items-center gap-2">
              <select value={statusFilter} onChange={(e) => handleFilterChange(e.target.value)}
                className="flex-1 text-xs border border-gray-200 rounded-lg px-2 py-1.5 focus:outline-none text-gray-600">
                <option value="">Tüm Belgeler</option>
                {Object.entries(STATUS_META).map(([v, { label }]) => (
                  <option key={v} value={v}>{label}</option>
                ))}
              </select>
              <button onClick={() => setListCollapsed(true)} title="Listeyi Kapat"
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
            </div>

            {/* Liste */}
            <div className="flex-1 overflow-y-auto divide-y divide-gray-100">
              {docs.length === 0
                ? <p className="text-center text-sm text-gray-400 p-6">Henüz belge yok</p>
                : docs.map((doc) => (
                  <button key={doc.id} onClick={() => selectDoc(doc)}
                    className={`w-full text-left px-4 py-3 hover:bg-zinc-50 transition-colors ${selected?.id === doc.id ? 'bg-zinc-50 border-l-2 border-zinc-700' : ''}`}>
                    <p className="text-sm font-medium text-gray-800 truncate">{doc.file_name}</p>
                    <p className="text-xs text-gray-400 mt-0.5">
                      {new Date(doc.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' })}
                      {doc.confidence_score != null && ` · %${Math.round(doc.confidence_score * 100)}`}
                    </p>
                    <div className="flex items-center gap-2 mt-1.5">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${STATUS_META[doc.status]?.color}`}>
                        {STATUS_META[doc.status]?.label}
                      </span>
                      {doc.risk_flags && doc.risk_flags.length > 0 && (
                        <span className="inline-flex items-center gap-0.5 text-xs text-orange-500 font-medium">
                          <svg className="w-3 h-3" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" /></svg>
                          {doc.risk_flags.length}
                        </span>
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
            {/* Split view: önizleme | OCR */}
            <div className="flex overflow-hidden" style={{ height: `${100 - bottomPct}%` }}>
              {/* Sol: Önizleme */}
              <div className="w-[45%] border-r border-gray-200 bg-gray-100 flex flex-col overflow-hidden">
                <div className="bg-white border-b border-gray-200 px-4 py-2.5 shrink-0 flex items-center justify-between">
                  <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Belge Önizleme</p>
                  <button onClick={() => setPreviewFullscreen(true)} title="Tam Ekran"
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

              {/* Sağ: Belge detayı */}
              <div className="flex-1 overflow-y-auto p-5 space-y-4">
                <div className="flex justify-between items-start gap-3">
                  <div className="min-w-0">
                    <h2 className="font-bold text-gray-800 truncate">{selected.file_name}</h2>
                    <p className="text-xs text-gray-400 mt-0.5">
                      {new Date(selected.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0 flex-wrap justify-end">
                    <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${STATUS_META[selected.status]?.color}`}>
                      {STATUS_META[selected.status]?.label}
                    </span>
                  </div>
                </div>

                {/* Gizli dosya inputu (yeniden yükleme) */}
                <input
                  ref={reuploadInputRef}
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0]
                    if (file) handleReupload(file)
                  }}
                />

                {/* Risk uyarı banner */}
                {selected.risk_flags && selected.risk_flags.length > 0 && (
                  <div className="bg-orange-50 border border-orange-200 rounded-xl p-3.5">
                    <div className="flex items-center justify-between mb-2">
                      <p className="text-xs font-semibold text-orange-700 flex items-center gap-1"><svg className="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" /></svg>Risk Uyarısı Tespit Edildi</p>
                      <button onClick={() => setRiskModal(true)} className="text-xs text-orange-600 hover:underline font-medium">
                        Ne anlama geliyor?
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1.5 mb-3">
                      {selected.risk_flags.map((f) => (
                        <span key={f} className="text-xs bg-orange-100 text-orange-700 px-2 py-0.5 rounded-full font-medium">
                          {RISK_META[f] || f}
                        </span>
                      ))}
                    </div>
                    {selected.status !== 'approved' && (
                      <div className="flex gap-2 pt-2 border-t border-orange-100">
                        <button
                          onClick={() => reuploadInputRef.current?.click()}
                          disabled={reuploading}
                          className="flex-1 text-xs bg-white border border-orange-200 text-orange-700 px-3 py-2 rounded-lg hover:bg-orange-50 disabled:opacity-50 font-medium"
                        >
                          {reuploading ? 'Yükleniyor...' : 'Yeni Belge Yükle'}
                        </button>
                        {deleteConfirm === selected.id ? (
                          <div className="flex-1 flex gap-1.5">
                            <button
                              onClick={async () => {
                                setDeleting(true)
                                try {
                                  await api.delete(`/documents/${selected.id}`)
                                  setSelected(null)
                                  setDeleteConfirm(null)
                                  await fetchDocs()
                                } finally { setDeleting(false) }
                              }}
                              disabled={deleting}
                              className="flex-1 text-xs bg-red-600 text-white px-3 py-2 rounded-lg hover:bg-red-700 disabled:opacity-50 font-medium"
                            >
                              {deleting ? 'Siliniyor...' : 'Evet, Sil'}
                            </button>
                            <button onClick={() => setDeleteConfirm(null)}
                              className="flex-1 text-xs bg-white border border-gray-200 text-gray-600 px-3 py-2 rounded-lg hover:bg-gray-50 font-medium">
                              İptal
                            </button>
                          </div>
                        ) : (
                          <button
                            onClick={() => setDeleteConfirm(selected.id)}
                            className="flex-1 text-xs bg-white border border-red-200 text-red-600 px-3 py-2 rounded-lg hover:bg-red-50 font-medium"
                          >
                            Sil
                          </button>
                        )}
                      </div>
                    )}
                    <p className="text-xs text-orange-600 mt-2 text-center">veya muhasebecinin incelemesini bekleyebilirsiniz</p>
                  </div>
                )}

                {/* Onaylanmamış belge silme (risksiz) */}
                {(!selected.risk_flags || selected.risk_flags.length === 0) && selected.status !== 'approved' && (
                  <div className="flex gap-2">
                    {selected.status === 'rejected' && (
                      <button
                        onClick={() => reuploadInputRef.current?.click()}
                        disabled={reuploading}
                        className="text-xs bg-zinc-900 text-white px-3 py-1.5 rounded-lg hover:bg-zinc-800 disabled:opacity-50 font-medium"
                      >
                        {reuploading ? 'Yükleniyor...' : 'Yeni Belge Yükle'}
                      </button>
                    )}
                    {deleteConfirm === selected.id ? (
                      <div className="flex gap-1.5">
                        <button
                          onClick={async () => {
                            setDeleting(true)
                            try {
                              await api.delete(`/documents/${selected.id}`)
                              setSelected(null)
                              setDeleteConfirm(null)
                              await fetchDocs()
                            } finally { setDeleting(false) }
                          }}
                          disabled={deleting}
                          className="text-xs bg-red-600 text-white px-3 py-1.5 rounded-lg hover:bg-red-700 disabled:opacity-50 font-medium"
                        >
                          {deleting ? 'Siliniyor...' : 'Evet, Sil'}
                        </button>
                        <button onClick={() => setDeleteConfirm(null)}
                          className="text-xs bg-white border border-gray-200 text-gray-600 px-3 py-1.5 rounded-lg hover:bg-gray-50 font-medium">
                          İptal
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setDeleteConfirm(selected.id)}
                        className="text-xs bg-red-50 text-red-600 border border-red-200 px-3 py-1.5 rounded-lg hover:bg-red-100 font-medium"
                      >
                        Sil
                      </button>
                    )}
                  </div>
                )}

                {selected.ocr_data && (
                  <div className="bg-white rounded-xl border border-gray-200 p-4">
                    <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3">OCR Sonuçları</p>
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
                        ['Güven',    selected.confidence_score != null ? `%${Math.round(selected.confidence_score * 100)}` : '—'],
                      ].map(([label, value]) => (
                        <div key={label}>
                          <p className="text-gray-400 text-xs">{label}</p>
                          <p className="text-gray-800 font-medium mt-0.5">{value || '—'}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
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
      {/* Risk Detay Modal */}
      {riskModal && selected?.risk_flags && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-gray-800">Risk Uyarıları Hakkında</h3>
              <button onClick={() => setRiskModal(false)} className="text-gray-400 hover:text-gray-600 text-xl leading-none">✕</button>
            </div>
            <div className="space-y-3">
              {selected.risk_flags.map((flag) => {
                const info = RISK_DETAIL[flag]
                return (
                  <div key={flag} className="bg-orange-50 border border-orange-100 rounded-xl p-3.5">
                    <p className="text-sm font-semibold text-orange-700 mb-1">{info?.title || RISK_META[flag] || flag}</p>
                    <p className="text-xs text-gray-600 leading-relaxed">{info?.desc}</p>
                    {info?.action && (
                      <p className="text-xs text-orange-700 font-medium mt-2">💡 {info.action}</p>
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
    </div>
  )
}
