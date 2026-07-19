import { useState } from 'react'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import NotificationBell from '../components/NotificationBell'
import { useAuthStore } from '../store/authStore'
import api from '../services/api'

interface ProfileForm {
  full_name: string
  phone: string
  address: string
  tax_number: string
  invoice_name: string
  company_name: string
  bio: string
  birth_date: string
  freelancer_start_date: string
}

export default function Profile() {
  const { user, setUser } = useAuthStore()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  const [form, setForm] = useState<ProfileForm>({
    full_name: user?.full_name ?? '',
    phone: user?.phone ?? '',
    address: user?.address ?? '',
    tax_number: user?.tax_number ?? '',
    invoice_name: user?.invoice_name ?? '',
    company_name: user?.company_name ?? '',
    bio: user?.bio ?? '',
    birth_date: (user as any)?.birth_date ?? '',
    freelancer_start_date: (user as any)?.freelancer_start_date ?? '',
  })

  const isAccountant = user?.role === 'accountant'

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    setForm((f) => ({ ...f, [e.target.name]: e.target.value }))
    setSaved(false)
    setError('')
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const payload: Record<string, string | null> = {}
      for (const [k, v] of Object.entries(form)) {
        payload[k] = v.trim() || null
      }
      const res = await api.put('/auth/profile', payload)
      setUser(res.data)
      setSaved(true)
    } catch {
      setError('Kaydedilemedi, lütfen tekrar deneyin.')
    } finally {
      setSaving(false)
    }
  }

  const initials = (user?.full_name || user?.email || '?')
    .split(' ')
    .map((w) => w[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)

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
        <span className="text-sm text-gray-500 ml-1">/ Profilim</span>
        <div className="ml-auto">
          <NotificationBell />
        </div>
      </nav>

      <div className="max-w-4xl mx-auto px-4 py-10">
        {/* Avatar + isim */}
        <div className="flex items-center gap-5 mb-8">
          <div className="w-16 h-16 rounded-full bg-zinc-900 text-white flex items-center justify-center text-xl font-bold shrink-0">
            {initials}
          </div>
          <div>
            <p className="text-lg font-semibold text-gray-800">{user?.full_name || user?.email}</p>
            <p className="text-sm text-gray-400">{user?.email}</p>
            <span className="inline-block mt-1 text-xs bg-zinc-50 text-zinc-700 px-2 py-0.5 rounded-full font-medium">
              {isAccountant ? 'Muhasebeci' : 'Freelancer'}
            </span>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="bg-white rounded-2xl border border-gray-200 p-6 space-y-5">
          <h2 className="text-base font-semibold text-gray-700 pb-1 border-b border-gray-100">
            Kişisel Bilgiler
          </h2>

          {/* Ad Soyad */}
          <Field label="Ad Soyad" name="full_name" value={form.full_name} onChange={handleChange}
            placeholder="Adınız ve soyadınız" />

          {/* Telefon */}
          <Field label="Telefon" name="phone" value={form.phone} onChange={handleChange}
            placeholder="+90 5xx xxx xx xx" type="tel" />

          {/* E-posta — sadece göster, değiştirilemez */}
          <div>
            <label className="block text-sm font-medium text-gray-600 mb-1">E-posta</label>
            <input
              readOnly
              value={user?.email ?? ''}
              className="w-full border border-gray-200 rounded-xl px-3 py-2.5 text-sm bg-gray-50 text-gray-400 cursor-not-allowed"
            />
          </div>

          {/* Adres */}
          <Field label="Adres" name="address" value={form.address} onChange={handleChange}
            placeholder="İl / İlçe / Mahalle" />

          <h2 className="text-base font-semibold text-gray-700 pb-1 border-b border-gray-100 pt-2">
            {isAccountant ? 'Mesleki Bilgiler' : 'Vergi Bilgileri'}
          </h2>

          {/* Vergi numarası — her iki rol için */}
          <Field
            label={isAccountant ? 'Vergi Numarası' : 'Vergi / TC Kimlik Numarası'}
            name="tax_number"
            value={form.tax_number}
            onChange={handleChange}
            placeholder={isAccountant ? '10 haneli vergi numarası' : 'Vergi veya TC kimlik no'}
          />

          {/* Faturadaki isim — yalnız freelancer */}
          {!isAccountant && (
            <div>
              <Field
                label="Faturadaki İsim"
                name="invoice_name"
                value={form.invoice_name}
                onChange={handleChange}
                placeholder="Fatura/SMM üzerindeki tam adınız"
              />
              <p className="text-xs text-gray-400 mt-1">Belge eşleştirme ve risk tespiti için kullanılır.</p>
            </div>
          )}

          {/* Firma adı — yalnız muhasebeci */}
          {isAccountant && (
            <Field label="Şirket / Büro Adı" name="company_name" value={form.company_name}
              onChange={handleChange} placeholder="Muhasebe bürosu veya şirket adı" />
          )}

          {/* Genç Girişimci Muafiyeti — yalnız freelancer */}
          {!isAccountant && (
            <>
              <h2 className="text-base font-semibold text-gray-700 pb-1 border-b border-gray-100 pt-2">
                Genç Girişimci Muafiyeti
              </h2>
              <p className="text-xs text-gray-400 -mt-2">
                GVK Mükerrer Md.20 — Serbest mesleğe başladığında 29 yaş veya altındaysanız,
                ilk 3 yıl yıllık 230.000 ₺'ye kadar gelir vergisinden muafsınız.
              </p>
              <Field label="Doğum Tarihi" name="birth_date" value={form.birth_date}
                onChange={handleChange} type="date" />
              <Field label="Serbest Mesleğe Başlangıç Tarihi" name="freelancer_start_date"
                value={form.freelancer_start_date} onChange={handleChange} type="date" />
            </>
          )}

          {/* Hakkımda */}
          <div>
            <label className="block text-sm font-medium text-gray-600 mb-1">
              {isAccountant ? 'Uzmanlık Alanları / Hakkımda' : 'Hakkımda'}
            </label>
            <textarea
              name="bio"
              value={form.bio}
              onChange={handleChange}
              rows={3}
              placeholder={
                isAccountant
                  ? 'Uzmanlık alanlarınız, deneyiminiz...'
                  : 'Serbest çalışma alanınız, kısa bio...'
              }
              className="w-full border border-gray-200 rounded-xl px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400 resize-none"
            />
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}

          <div className="flex items-center justify-between pt-1">
            {saved ? (
              <span className="text-sm text-green-600 font-medium">Kaydedildi</span>
            ) : (
              <span />
            )}
            <button
              type="submit"
              disabled={saving}
              className="bg-zinc-900 text-white text-sm font-medium px-5 py-2.5 rounded-xl hover:bg-zinc-800 disabled:opacity-50 transition-colors"
            >
              {saving ? 'Kaydediliyor...' : 'Kaydet'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function Field({
  label, name, value, onChange, placeholder, type = 'text',
}: {
  label: string
  name: string
  value: string
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void
  placeholder?: string
  type?: string
}) {
  return (
    <div>
      <label className="block text-sm font-medium text-gray-600 mb-1">{label}</label>
      <input
        type={type}
        name={name}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        className="w-full border border-gray-200 rounded-xl px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
      />
    </div>
  )
}
