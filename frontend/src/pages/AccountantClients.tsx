import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import NotificationBell from '../components/NotificationBell'
import api from '../services/api'
import { getPendingInvites, acceptInvite, rejectInvite } from '../services/api'
import type { Partnership } from '../services/api'

interface Client {
  id: string
  freelancer_id: string
  freelancer_email: string
  freelancer_name: string | null
  accepted_at: string
  doc_count: number
}

export default function AccountantClients() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [clients, setClients] = useState<Client[]>([])
  const [invites, setInvites] = useState<Partnership[]>([])
  const [loading, setLoading] = useState(true)
  const [actionId, setActionId] = useState<string | null>(null)

  const fetchAll = async () => {
    try {
      const [clientRes, inviteRes] = await Promise.all([
        api.get<Client[]>('/accountant/clients'),
        getPendingInvites(),
      ])
      setClients(clientRes.data)
      setInvites(inviteRes.data)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchAll() }, [])

  const handleAccept = async (id: string) => {
    setActionId(id)
    try { await acceptInvite(id); await fetchAll() } finally { setActionId(null) }
  }

  const handleReject = async (id: string) => {
    setActionId(id)
    try { await rejectInvite(id); await fetchAll() } finally { setActionId(null) }
  }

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
        <span className="text-sm text-gray-500 ml-1">/ Müşterilerim</span>
        <div className="ml-auto">
          <NotificationBell />
        </div>
      </nav>

      <div className="max-w-4xl mx-auto px-4 py-10 space-y-8">

        {/* Bekleyen davetler */}
        {(loading || invites.length > 0) && (
          <section>
            <h2 className="text-base font-semibold text-gray-700 mb-3 flex items-center gap-2">
              Bekleyen Davetler
              {invites.length > 0 && (
                <span className="bg-red-500 text-white text-xs font-bold px-1.5 py-0.5 rounded-full">
                  {invites.length}
                </span>
              )}
            </h2>

            {loading ? (
              <p className="text-gray-400 text-sm">Yükleniyor...</p>
            ) : (
              <div className="space-y-3">
                {invites.map((inv) => (
                  <div
                    key={inv.id}
                    className="bg-white rounded-2xl border border-zinc-200 px-5 py-4 flex items-center gap-4"
                  >
                    <div className="w-10 h-10 rounded-full bg-zinc-100 text-zinc-700 flex items-center justify-center font-semibold text-sm shrink-0">
                      {(inv.freelancer_name || inv.freelancer_email || '?')[0].toUpperCase()}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-semibold text-gray-800 truncate">
                        {inv.freelancer_name || inv.freelancer_email}
                      </p>
                      <p className="text-xs text-gray-400 truncate">{inv.freelancer_email}</p>
                      <p className="text-xs text-gray-400 mt-0.5">
                        {new Date(inv.invited_at).toLocaleDateString('tr-TR', {
                          day: 'numeric', month: 'long', year: 'numeric',
                        })}
                      </p>
                    </div>
                    <div className="flex gap-2 shrink-0">
                      <button
                        onClick={() => handleAccept(inv.id)}
                        disabled={actionId === inv.id}
                        className="text-xs bg-green-600 text-white px-3 py-1.5 rounded-lg hover:bg-green-700 font-medium disabled:opacity-50"
                      >
                        Kabul Et
                      </button>
                      <button
                        onClick={() => handleReject(inv.id)}
                        disabled={actionId === inv.id}
                        className="text-xs bg-white text-red-600 border border-red-200 px-3 py-1.5 rounded-lg hover:bg-red-50 font-medium disabled:opacity-50"
                      >
                        Reddet
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Aktif müşteriler */}
        <section>
          <h2 className="text-base font-semibold text-gray-700 mb-3">Aktif Müşteriler</h2>

          {loading ? (
            <p className="text-gray-400 text-sm text-center py-10">Yükleniyor...</p>
          ) : clients.length === 0 ? (
            <div className="bg-white rounded-2xl border border-gray-200 p-12 text-center">
              <svg className="w-10 h-10 text-zinc-200 mx-auto mb-3" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z" /></svg>
              <p className="text-gray-500 text-sm">Henüz aktif müşteriniz yok.</p>
              <p className="text-gray-400 text-xs mt-1">Freelancer'lar sizi davet ettiğinde burada görünecekler.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {clients.map((c) => (
                <Link
                  key={c.id}
                  to={`/accountant/clients/${c.freelancer_id}`}
                  className="bg-white rounded-2xl border border-gray-200 px-5 py-4 flex items-center gap-4 hover:border-zinc-200 hover:bg-zinc-50/30 transition-colors"
                >
                  <div className="w-10 h-10 rounded-full bg-zinc-100 text-zinc-700 flex items-center justify-center font-semibold text-sm shrink-0">
                    {(c.freelancer_name || c.freelancer_email)[0].toUpperCase()}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-semibold text-gray-800 truncate">
                      {c.freelancer_name || c.freelancer_email}
                    </p>
                    <p className="text-xs text-gray-400 truncate">{c.freelancer_email}</p>
                  </div>
                  <div className="text-right shrink-0">
                    <p className="text-sm font-semibold text-gray-700">{c.doc_count}</p>
                    <p className="text-xs text-gray-400">belge</p>
                  </div>
                  <span className="text-xs bg-green-100 text-green-700 px-2.5 py-1 rounded-full font-medium shrink-0">
                    Aktif
                  </span>
                </Link>
              ))}
            </div>
          )}
        </section>

      </div>
    </div>
  )
}
