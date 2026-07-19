import { useEffect, useRef, useState } from 'react'
import api from '../services/api'
import { useAuthStore } from '../store/authStore'

interface Message {
  id: string
  sender_id: string
  sender_email: string
  sender_name: string | null
  content: string
  created_at: string
}

export default function MessageThread({ documentId }: { documentId: string }) {
  const { user } = useAuthStore()
  const [messages, setMessages] = useState<Message[]>([])
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  const fetchMessages = async () => {
    try {
      const res = await api.get<Message[]>(`/messages/${documentId}`)
      setMessages(res.data)
    } catch { /* sessiz */ }
  }

  useEffect(() => {
    fetchMessages()
    const interval = setInterval(fetchMessages, 5000)
    return () => clearInterval(interval)
  }, [documentId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!text.trim()) return
    setSending(true)
    try {
      await api.post('/messages', { document_id: documentId, content: text.trim() })
      setText('')
      await fetchMessages()
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="flex flex-col h-full">
      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-3">Geçmiş</p>

      <div className="flex-1 overflow-y-auto space-y-3 min-h-0 mb-3">
        {messages.length === 0 ? (
          <p className="text-sm text-gray-400 text-center py-4">Henüz kayıt yok.</p>
        ) : (
          messages.map((msg) => {
            const isSystem = msg.content.startsWith('✓ ') || msg.content.startsWith('↩ ') || msg.content.startsWith('Red Nedeni:')
            const isMe = msg.sender_id === user?.id
            if (isSystem) {
              return (
                <div key={msg.id} className="flex justify-center">
                  <div className="text-xs text-gray-500 bg-gray-100 rounded-full px-3 py-1 max-w-xs text-center">
                    {msg.content}
                    <span className="ml-2 opacity-50">
                      {new Date(msg.created_at).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })}
                    </span>
                  </div>
                </div>
              )
            }
            return (
              <div key={msg.id} className={`flex ${isMe ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-xs rounded-2xl px-4 py-2.5 text-sm ${
                  isMe ? 'bg-zinc-800 text-white' : 'bg-gray-100 text-gray-800'
                }`}>
                  {!isMe && (
                    <p className="text-xs font-medium mb-1 opacity-70">
                      {msg.sender_name || msg.sender_email}
                    </p>
                  )}
                  <p>{msg.content}</p>
                  <p className="text-xs mt-1 opacity-60">
                    {new Date(msg.created_at).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })}
                  </p>
                </div>
              </div>
            )
          })
        )}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={handleSend} className="flex gap-2 shrink-0">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Bir şey yazın..."
          className="flex-1 border border-gray-200 rounded-xl px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-zinc-400"
        />
        <button
          type="submit"
          disabled={sending || !text.trim()}
          className="bg-zinc-800 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-zinc-700 disabled:opacity-50"
        >
          Gönder
        </button>
      </form>
    </div>
  )
}
