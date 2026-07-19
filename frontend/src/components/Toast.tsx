import { useToastStore } from '../store/toastStore'

const COLORS = {
  error:   'bg-red-50 border-red-200 text-red-800',
  success: 'bg-emerald-50 border-emerald-200 text-emerald-800',
  info:    'bg-zinc-50 border-zinc-200 text-zinc-800',
}

const ICONS = { error: '✕', success: '✓', info: 'ℹ' }

export default function Toast() {
  const { toasts, removeToast } = useToastStore()

  if (!toasts.length) return null

  return (
    <div className="fixed bottom-5 right-5 z-[999] flex flex-col gap-2 max-w-sm">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`flex items-start gap-3 border rounded-xl px-4 py-3 shadow-md text-sm ${COLORS[t.type]}`}
        >
          <span className="font-bold shrink-0">{ICONS[t.type]}</span>
          <span className="flex-1">{t.message}</span>
          <button onClick={() => removeToast(t.id)} className="shrink-0 opacity-50 hover:opacity-100 text-base leading-none">×</button>
        </div>
      ))}
    </div>
  )
}
