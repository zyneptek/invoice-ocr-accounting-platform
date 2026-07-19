import { useEffect, useState } from 'react'
import { useNavigate, useParams, Link } from 'react-router-dom'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import NotificationBell from '../components/NotificationBell'
import api from '../services/api'

interface FreelancerProfileData {
  id: string
  email: string
  full_name: string | null
  phone: string | null
  address: string | null
  tax_number: string | null
  invoice_name: string | null
  bio: string | null
}

export default function FreelancerProfile() {
  const { freelancerId } = useParams<{ freelancerId: string }>()
  const navigate = useNavigate()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [profile, setProfile] = useState<FreelancerProfileData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!freelancerId) return
    api.get<FreelancerProfileData>(`/accountant/clients/${freelancerId}/profile`)
      .then((r) => setProfile(r.data))
      .catch(() => setError('Profil yüklenemedi.'))
      .finally(() => setLoading(false))
  }, [freelancerId])

  const initials = (profile?.full_name || profile?.email || '?')
    .split(' ').map((w) => w[0]).join('').toUpperCase().slice(0, 2)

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
        <span className="text-sm text-gray-500 ml-1">/ Müşteri Profili</span>
        <div className="ml-auto flex items-center gap-3">
          <NotificationBell />
          <button onClick={() => navigate(-1)} className="text-sm text-gray-400 hover:text-gray-700">← Geri</button>
        </div>
      </nav>

      <div className="max-w-xl mx-auto px-4 py-10">
        {loading ? (
          <p className="text-center text-gray-400 text-sm py-20">Yükleniyor...</p>
        ) : error ? (
          <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl px-4 py-3 text-sm">{error}</div>
        ) : profile && (
          <div className="bg-white rounded-2xl border border-gray-200 p-6 space-y-5">
            {/* Avatar + isim */}
            <div className="flex items-center gap-4">
              <div className="w-16 h-16 rounded-full bg-zinc-900 text-white flex items-center justify-center text-xl font-bold shrink-0">
                {initials}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-lg font-semibold text-gray-800">{profile.full_name || profile.email}</p>
                <p className="text-sm text-gray-400 truncate">{profile.email}</p>
                <span className="inline-block mt-1 text-xs bg-zinc-100 text-zinc-700 px-2 py-0.5 rounded-full font-medium">
                  Freelancer
                </span>
              </div>
            </div>

            {/* Mesaj gönder */}
            <Link
              to="/messages"
              className="flex items-center justify-center gap-2 w-full border border-zinc-300 text-zinc-700 hover:bg-zinc-50 px-4 py-2.5 rounded-xl text-sm font-medium transition-colors"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
              </svg>
              Mesaj Gönder
            </Link>

            <hr className="border-gray-100" />

            {/* İletişim */}
            <div className="space-y-3">
              <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide">İletişim</h2>
              <InfoRow icon="✉️" label="E-posta" value={profile.email} href={`mailto:${profile.email}`} />
              {profile.phone && (
                <InfoRow icon="📞" label="Telefon" value={profile.phone} href={`tel:${profile.phone}`} />
              )}
              {profile.address && (
                <InfoRow icon="📍" label="Adres" value={profile.address} />
              )}
            </div>

            {(profile.tax_number || profile.bio) && <hr className="border-gray-100" />}

            {(profile.tax_number || profile.invoice_name) && (
              <div className="space-y-3">
                <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide">Vergi Bilgileri</h2>
                {profile.tax_number && (
                  <InfoRow icon="🔢" label="Vergi / TC No" value={profile.tax_number} />
                )}
                {profile.invoice_name && (
                  <InfoRow icon="🧾" label="Faturadaki İsim" value={profile.invoice_name} />
                )}
              </div>
            )}

            {profile.bio && (
              <div>
                <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-2">Hakkında</h2>
                <p className="text-sm text-gray-700 whitespace-pre-line">{profile.bio}</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

function InfoRow({ icon, label, value, href }: {
  icon: string; label: string; value: string; href?: string
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="text-base shrink-0 mt-0.5">{icon}</span>
      <div className="min-w-0">
        <p className="text-xs text-gray-400">{label}</p>
        {href ? (
          <a href={href} className="text-sm text-zinc-700 hover:underline break-all">{value}</a>
        ) : (
          <p className="text-sm text-gray-800 break-all">{value}</p>
        )}
      </div>
    </div>
  )
}
