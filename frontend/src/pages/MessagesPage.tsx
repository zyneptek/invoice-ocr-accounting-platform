import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import AppSidebar from '../components/AppSidebar'
import Logo from '../components/Logo'
import NotificationBell from '../components/NotificationBell'
import MessagesButton from '../components/MessagesButton'
import { useAuthStore } from '../store/authStore'
import api from '../services/api'
import { getMyPartnership } from '../services/api'
import type { Partnership } from '../services/api'

interface Message {
  id: string
  sender_id: string
  sender_email: string
  sender_name: string | null
  content: string
  is_read: boolean
  created_at: string
}

interface Conversation {
  partnership_id: string
  other_name: string | null
  other_email: string
  last_message: string | null
  last_message_at: string | null
  unread_count: number
}

// ---------------------------------------------------------------------------
// Chat paneli — hem freelancer hem muhasebeci kullanır
// ---------------------------------------------------------------------------
function ChatPanel({
  partnershipId,
  otherName,
  currentUserId,
}: {
  partnershipId: string
  otherName: string
  currentUserId: string
}) {
  const [messages, setMessages] = useState<Message[]>([])
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  const fetchMessages = async () => {
    try {
      const r = await api.get<Message[]>(`/messages/general?partnership_id=${partnershipId}`)
      setMessages(r.data)
    } catch { /* sessiz */ }
  }

  useEffect(() => {
    setMessages([])
    setText('')
    fetchMessages()
    const iv = setInterval(fetchMessages, 5_000)
    return () => clearInterval(iv)
  }, [partnershipId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!text.trim()) return
    setSending(true)
    try {
      await api.post('/messages', { content: text.trim(), partnership_id: partnershipId })
      setText('')
      await fetchMessages()
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto space-y-3 px-4 py-4 min-h-0">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center">
            <svg className="w-10 h-10 text-zinc-200 mx-auto mb-2" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" /></svg>
            <p className="text-sm text-gray-400">Henüz mesaj yok. İlk mesajı siz gönderin!</p>
          </div>
        ) : (
          messages.map((msg) => {
            const isMe = msg.sender_id === currentUserId
            return (
              <div key={msg.id} className={`flex ${isMe ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-sm rounded-2xl px-4 py-2.5 text-sm ${
                  isMe ? 'bg-zinc-800 text-white' : 'bg-white border border-gray-200 text-gray-800'
                }`}>
                  {!isMe && (
                    <p className="text-xs font-medium mb-1 opacity-60">
                      {msg.sender_name || msg.sender_email}
                    </p>
                  )}
                  <p className="leading-relaxed">{msg.content}</p>
                  <p className={`text-xs mt-1.5 ${isMe ? 'opacity-60 text-right' : 'text-gray-400'}`}>
                    {new Date(msg.created_at).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })}
                    {' · '}
                    {new Date(msg.created_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' })}
                  </p>
                </div>
              </div>
            )
          })
        )}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={handleSend} className="flex gap-2 px-4 py-3 border-t border-gray-200 shrink-0 bg-white">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={`${otherName}'a mesaj yazın...`}
          className="flex-1 border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
        />
        <button
          type="submit"
          disabled={sending || !text.trim()}
          className="bg-zinc-900 text-white px-5 py-2.5 rounded-xl text-sm font-medium hover:bg-zinc-800 disabled:opacity-50"
        >
          Gönder
        </button>
      </form>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Ana sayfa
// ---------------------------------------------------------------------------
export default function MessagesPage() {
  const { user } = useAuthStore()
  const navigate = useNavigate()
  const [sidebarOpen, setSidebarOpen] = useState(false)

  // Freelancer state
  const [partnership, setPartnership] = useState<Partnership | null | undefined>(undefined)

  // Muhasebeci state
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [selectedConv, setSelectedConv] = useState<Conversation | null>(null)
  const [convsLoading, setConvsLoading] = useState(false)

  const isAccountant = user?.role === 'accountant'

  useEffect(() => {
    if (isAccountant) {
      setConvsLoading(true)
      api.get<Conversation[]>('/messages/conversations')
        .then((r) => {
          setConversations(r.data)
          if (r.data.length > 0) setSelectedConv(r.data[0])
        })
        .finally(() => setConvsLoading(false))
    } else {
      getMyPartnership()
        .then((r) => setPartnership(r.data))
        .catch(() => setPartnership(null))
    }
  }, [isAccountant])

  const noPartnership = !isAccountant && (
    partnership === null || (partnership && partnership.status !== 'active')
  )

  return (
    <div className="h-screen bg-gray-50 flex flex-col overflow-hidden">
      <AppSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <nav className="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-4 shrink-0">
        <button onClick={() => setSidebarOpen(true)} className="text-gray-400 hover:text-gray-700 p-1.5 rounded-lg hover:bg-gray-100">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <Logo />
        <span className="text-sm text-gray-500 ml-1">/ Mesajlar</span>
        <div className="ml-auto flex items-center gap-2">
          <MessagesButton />
          <NotificationBell />
        </div>
      </nav>

      {/* Freelancer — aktif eşleşme yok */}
      {noPartnership && (
        <div className="flex-1 flex flex-col items-center justify-center text-center px-4">
          <svg className="w-12 h-12 text-zinc-200 mx-auto mb-3" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" /></svg>
          <p className="text-gray-600 font-medium">Aktif bir muhasebeci eşleşmeniz yok</p>
          <p className="text-sm text-gray-400 mt-1">Mesajlaşmak için önce bir muhasebeci davet edin.</p>
          <button onClick={() => navigate('/dashboard')}
            className="mt-4 bg-zinc-900 text-white px-5 py-2 rounded-xl text-sm font-medium hover:bg-zinc-800">
            Ana Sayfaya Dön
          </button>
        </div>
      )}

      {/* Freelancer — aktif eşleşme var */}
      {!isAccountant && partnership?.status === 'active' && (
        <div className="flex-1 overflow-hidden max-w-2xl w-full mx-auto flex flex-col py-4 px-4">
          <div className="bg-white rounded-2xl border border-gray-200 px-4 py-3 mb-4 flex items-center gap-3 shrink-0">
            <div className="w-9 h-9 rounded-full bg-zinc-100 text-zinc-700 flex items-center justify-center font-bold text-sm">
              {(partnership.accountant_name || partnership.accountant_email || '?')[0].toUpperCase()}
            </div>
            <div>
              <p className="text-sm font-semibold text-gray-800">
                {partnership.accountant_name || partnership.accountant_email}
              </p>
              <p className="text-xs text-green-600 font-medium">● Aktif eşleşme</p>
            </div>
          </div>
          <div className="flex-1 bg-white rounded-2xl border border-gray-200 overflow-hidden flex flex-col">
            <ChatPanel
              partnershipId={partnership.id}
              otherName={partnership.accountant_name || partnership.accountant_email || 'Muhasebeci'}
              currentUserId={user!.id}
            />
          </div>
        </div>
      )}

      {/* Muhasebeci — iki panel */}
      {isAccountant && (
        <div className="flex flex-1 overflow-hidden">
          {/* Sol: müşteri listesi */}
          <div className="w-72 shrink-0 border-r border-gray-200 bg-white flex flex-col">
            <div className="px-4 py-3 border-b border-gray-100">
              <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Müşteriler</p>
            </div>
            <div className="flex-1 overflow-y-auto divide-y divide-gray-100">
              {convsLoading ? (
                <p className="text-center text-sm text-gray-400 p-6">Yükleniyor...</p>
              ) : conversations.length === 0 ? (
                <p className="text-center text-sm text-gray-400 p-6">Aktif müşteri yok</p>
              ) : (
                conversations.map((conv) => (
                  <button
                    key={conv.partnership_id}
                    onClick={() => setSelectedConv(conv)}
                    className={`w-full text-left px-4 py-3.5 hover:bg-zinc-50 transition-colors ${
                      selectedConv?.partnership_id === conv.partnership_id
                        ? 'bg-zinc-50 border-l-2 border-zinc-700'
                        : ''
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className="w-9 h-9 rounded-full bg-zinc-100 text-zinc-700 flex items-center justify-center font-bold text-sm shrink-0">
                        {(conv.other_name || conv.other_email)[0].toUpperCase()}
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between">
                          <p className="text-sm font-semibold text-gray-800 truncate">
                            {conv.other_name || conv.other_email}
                          </p>
                          {conv.unread_count > 0 && (
                            <span className="ml-2 min-w-[18px] h-[18px] bg-zinc-700 text-white text-[10px] font-bold rounded-full flex items-center justify-center px-1 shrink-0">
                              {conv.unread_count}
                            </span>
                          )}
                        </div>
                        {conv.last_message && (
                          <p className="text-xs text-gray-400 truncate mt-0.5">{conv.last_message}</p>
                        )}
                        {conv.last_message_at && (
                          <p className="text-xs text-gray-300 mt-0.5">
                            {new Date(conv.last_message_at).toLocaleDateString('tr-TR', { day: 'numeric', month: 'short' })}
                          </p>
                        )}
                      </div>
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>

          {/* Sağ: sohbet */}
          <div className="flex-1 overflow-hidden flex flex-col bg-gray-50">
            {!selectedConv ? (
              <div className="flex-1 flex flex-col items-center justify-center text-center">
                <svg className="w-10 h-10 text-zinc-200 mx-auto mb-2" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" /></svg>
                <p className="text-sm text-gray-400">Soldaki listeden bir müşteri seçin</p>
              </div>
            ) : (
              <>
                <div className="bg-white border-b border-gray-200 px-5 py-3 shrink-0 flex items-center gap-3">
                  <div className="w-8 h-8 rounded-full bg-zinc-100 text-zinc-700 flex items-center justify-center font-bold text-sm">
                    {(selectedConv.other_name || selectedConv.other_email)[0].toUpperCase()}
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-gray-800">
                      {selectedConv.other_name || selectedConv.other_email}
                    </p>
                    <p className="text-xs text-gray-400">{selectedConv.other_email}</p>
                  </div>
                </div>
                <div className="flex-1 overflow-hidden flex flex-col">
                  <ChatPanel
                    key={selectedConv.partnership_id}
                    partnershipId={selectedConv.partnership_id}
                    otherName={selectedConv.other_name || selectedConv.other_email}
                    currentUserId={user!.id}
                  />
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
