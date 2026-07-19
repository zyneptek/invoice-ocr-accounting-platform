import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../services/api'

export default function MessagesButton() {
  const [count, setCount] = useState(0)
  const navigate = useNavigate()

  const fetchCount = async () => {
    try {
      const r = await api.get<{ count: number }>('/messages/unread-count')
      setCount(r.data.count)
    } catch { /* sessiz */ }
  }

  useEffect(() => {
    fetchCount()
    const iv = setInterval(fetchCount, 10_000)
    return () => clearInterval(iv)
  }, [])

  return (
    <button
      onClick={() => navigate('/messages')}
      className="relative p-1.5 text-zinc-500 hover:text-zinc-800 rounded-lg hover:bg-zinc-100"
      title="Mesajlar"
    >
      <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round"
          d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
      </svg>
      {count > 0 && (
        <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center px-0.5">
          {count > 9 ? '9+' : count}
        </span>
      )}
    </button>
  )
}
