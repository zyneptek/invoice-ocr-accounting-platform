import { useCallback, useEffect, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { uploadDocuments, getDocuments } from '../services/api'
import type { DocumentOut } from '../services/api'
import { Link } from 'react-router-dom'
import { useAuthStore } from '../store/authStore'
import Logo from '../components/Logo'

const STATUS_META: Record<string, { label: string; color: string }> = {
  uploaded:   { label: 'Yüklendi',   color: 'bg-zinc-100 text-zinc-600'        },
  processed:  { label: 'İşlendi',    color: 'bg-blue-100 text-blue-700'        },
  approved:   { label: 'Onaylandı',  color: 'bg-emerald-100 text-emerald-700'  },
  rejected:   { label: 'Reddedildi', color: 'bg-red-100 text-red-700'          },
}

const RISK_META: Record<string, { label: string; color: string }> = {
  duplicate:      { label: 'Mükerrer',         color: 'bg-red-100 text-red-700'     },
  low_confidence: { label: 'Düşük Güven',      color: 'bg-amber-100 text-amber-700' },
  amount_anomaly: { label: 'Tutar Anomalisi',  color: 'bg-amber-100 text-amber-700' },
  old_document:   { label: 'Eski Belge',       color: 'bg-zinc-100 text-zinc-600'   },
  vat_mismatch:   { label: 'KDV Tutarsızlığı', color: 'bg-red-100 text-red-700'     },
}

function RiskBadge({ flag }: { flag: string }) {
  const meta = RISK_META[flag] ?? { label: flag, color: 'bg-gray-100 text-gray-600' }
  return (
    <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium ${meta.color}`}>
      <svg className="w-3 h-3 shrink-0" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" /></svg>
      {meta.label}
    </span>
  )
}

function StatusBadge({ status }: { status: string }) {
  const meta = STATUS_META[status] ?? { label: status, color: 'bg-gray-100 text-gray-600' }
  return (
    <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${meta.color}`}>
      {meta.label}
    </span>
  )
}

export default function Upload() {
  const { user, logout } = useAuthStore()
  const [pending, setPending] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const [documents, setDocuments] = useState<DocumentOut[]>([])

  const fetchDocuments = async () => {
    try {
      const res = await getDocuments()
      setDocuments(res.data)
    } catch {
      // sessizce geç
    }
  }

  useEffect(() => {
    fetchDocuments()
    const interval = setInterval(fetchDocuments, 4000)
    return () => clearInterval(interval)
  }, [])

  const onDrop = useCallback((accepted: File[]) => {
    setError('')
    if (accepted.length + pending.length > 20) {
      setError('Tek seferde en fazla 20 dosya seçilebilir')
      return
    }
    setPending((prev) => [...prev, ...accepted])
  }, [pending])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/pdf': [],
      'image/png': [],
      'image/jpeg': [],
      'image/jpg': [],
      'application/xml': ['.xml'],
      'text/xml': ['.xml'],
      'application/zip': ['.zip'],
      'application/x-zip-compressed': ['.zip'],
    },
    maxSize: 50 * 1024 * 1024,
    onDropRejected: (rejections) => {
      setError(rejections.map((r) => `${r.file.name}: ${r.errors[0].message}`).join(' | '))
    },
  })

  const handleUpload = async () => {
    if (!pending.length) return
    setUploading(true)
    setError('')
    try {
      await uploadDocuments(pending)
      setPending([])
      await fetchDocuments()
    } catch (e: any) {
      setError(e.response?.data?.detail ?? 'Yükleme başarısız')
    } finally {
      setUploading(false)
    }
  }

  const removePending = (index: number) => {
    setPending((prev) => prev.filter((_, i) => i !== index))
  }

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Navbar */}
      <nav className="bg-white border-b border-gray-200 px-6 py-4 flex justify-between items-center">
        <Logo />
        <div className="flex items-center gap-4">
          <span className="text-sm text-gray-500">{user?.full_name || user?.email}</span>
          <Link to="/dashboard" className="text-sm text-gray-500 hover:text-gray-800">Panel</Link>
          <button onClick={logout} className="text-sm text-red-500 hover:text-red-700">Çıkış</button>
        </div>
      </nav>

      <div className="max-w-3xl mx-auto px-4 py-8">
        <h1 className="text-2xl font-bold text-gray-800 mb-1">Belge Yükle</h1>
        <p className="text-sm text-gray-500 mb-3">PDF, PNG, JPG, XML (e-fatura) veya ZIP (toplu) · Maks. 20 dosya · 10 MB/dosya</p>
        <div className="bg-zinc-50 border border-zinc-300 rounded-xl px-4 py-3 mb-5 text-sm text-zinc-700 flex gap-2">
          <span className="shrink-0">ℹ️</span>
          <span>
            Hem <strong>gider belgelerinizi</strong> (aldığınız faturalar, kira, ekipman) hem de
            {' '}<strong>gelir belgelerinizi</strong> (düzenlediğiniz fatura, serbest meslek makbuzu, tahsilat makbuzu) yükleyebilirsiniz.
            Sistem belge türünü otomatik tespit eder.
          </span>
        </div>

        {/* Dropzone */}
        <div
          {...getRootProps()}
          className={`border-2 border-dashed rounded-2xl p-10 text-center cursor-pointer transition-all ${
            isDragActive
              ? 'border-zinc-300 bg-zinc-50'
              : 'border-gray-200 bg-white hover:border-zinc-300 hover:bg-zinc-50/30'
          }`}
        >
          <input {...getInputProps()} />
          <div className="text-4xl mb-3">📄</div>
          <p className="text-gray-600 font-medium">
            {isDragActive ? 'Dosyaları bırakın...' : 'Dosyaları sürükleyin veya tıklayın'}
          </p>
          <p className="text-gray-400 text-xs mt-1">PDF, PNG, JPG, XML — veya toplu yükleme için ZIP</p>
        </div>

        {/* Pending files */}
        {pending.length > 0 && (
          <div className="mt-4 bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
            {pending.map((f, i) => (
              <div key={i} className="flex justify-between items-center px-4 py-3">
                <div className="flex items-center gap-3">
                  <span className="text-gray-400 text-sm">📎</span>
                  <span className="text-sm text-gray-700">{f.name}</span>
                  <span className="text-xs text-gray-400">{(f.size / 1024).toFixed(0)} KB</span>
                </div>
                <button onClick={() => removePending(i)} className="text-gray-300 hover:text-red-400 text-lg leading-none">×</button>
              </div>
            ))}
          </div>
        )}

        {error && (
          <div className="mt-3 bg-red-50 border border-red-200 text-red-700 rounded-lg px-4 py-3 text-sm">
            {error}
          </div>
        )}

        {pending.length > 0 && (
          <button
            onClick={handleUpload}
            disabled={uploading}
            className="mt-4 w-full bg-zinc-900 text-white py-2.5 rounded-xl font-medium text-sm hover:bg-zinc-800 disabled:opacity-50 transition-colors"
          >
            {uploading ? 'Yükleniyor...' : `${pending.length} Dosyayı Yükle`}
          </button>
        )}

        {/* Document list */}
        <div className="mt-10">
          <h2 className="text-base font-semibold text-gray-700 mb-3">Belgelerim</h2>
          {documents.length === 0 ? (
            <div className="bg-white rounded-2xl border border-gray-200 p-10 text-center text-gray-400 text-sm">
              Henüz belge yok.
            </div>
          ) : (
            <div className="bg-white rounded-2xl border border-gray-200 divide-y divide-gray-100">
              {documents.map((doc) => (
                <div key={doc.id} className="px-5 py-4">
                  <div className="flex justify-between items-start">
                    <div>
                      <p className="text-sm font-medium text-gray-800">{doc.file_name}</p>
                      <p className="text-xs text-gray-400 mt-0.5">
                        {new Date(doc.created_at).toLocaleDateString('tr-TR', {
                          day: 'numeric', month: 'long', year: 'numeric',
                        })}
                        {doc.confidence_score != null && (
                          <span className="ml-2 text-gray-400">
                            · Güven: %{Math.round(doc.confidence_score * 100)}
                          </span>
                        )}
                      </p>
                    </div>
                    <StatusBadge status={doc.status} />
                  </div>
                  {doc.risk_flags && doc.risk_flags.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {doc.risk_flags.map((flag) => (
                        <RiskBadge key={flag} flag={flag} />
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
