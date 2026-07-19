interface Deadline {
  label: string
  detail: string
  date: Date
  daysLeft: number
}

function buildDeadlines(): Deadline[] {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const y = today.getFullYear()
  const m = today.getMonth() + 1

  const make = (label: string, detail: string, date: Date): Deadline => {
    const daysLeft = Math.ceil((date.getTime() - today.getTime()) / 86400000)
    return { label, detail, date, daysLeft }
  }

  const results: Deadline[] = []

  // KDV: takip eden ayın 28'i
  for (let offset = 0; offset <= 3; offset++) {
    let mo = m + offset; let yr = y
    if (mo > 12) { mo -= 12; yr++ }
    const d = make('KDV Beyannamesi', `${yr}/${String(mo).padStart(2, '0')} dönemi`, new Date(yr, mo - 1, 28))
    if (d.daysLeft >= 0) { results.push(d); break }
  }

  // Muhtasar: takip eden ayın 26'sı
  for (let offset = 0; offset <= 3; offset++) {
    let mo = m + offset; let yr = y
    if (mo > 12) { mo -= 12; yr++ }
    const d = make('Muhtasar Beyannamesi', `${yr}/${String(mo).padStart(2, '0')} dönemi`, new Date(yr, mo - 1, 26))
    if (d.daysLeft >= 0) { results.push(d); break }
  }

  // Geçici Vergi: Q1→May17, Q2→Aug17, Q3→Nov17, Q4→Feb17 ertesi yıl
  const geciciList = [
    make('Geçici Vergi (Ç1)', `${y} 1. dönem`, new Date(y, 4, 17)),
    make('Geçici Vergi (Ç2)', `${y} 2. dönem`, new Date(y, 7, 17)),
    make('Geçici Vergi (Ç3)', `${y} 3. dönem`, new Date(y, 10, 17)),
    make('Geçici Vergi (Ç4)', `${y} 4. dönem`, new Date(y + 1, 1, 17)),
  ]
  const nextGecici = geciciList.find((d) => d.daysLeft >= 0)
  if (nextGecici) results.push(nextGecici)

  // Yıllık Gelir Vergisi: 31 Mart
  const gvThis = make('Yıllık Gelir Vergisi', `${y - 1} yılı geliri`, new Date(y, 2, 31))
  results.push(gvThis.daysLeft >= 0 ? gvThis : make('Yıllık Gelir Vergisi', `${y} yılı geliri`, new Date(y + 1, 2, 31)))

  return results.sort((a, b) => a.date.getTime() - b.date.getTime())
}

function urgency(daysLeft: number) {
  if (daysLeft <= 7)  return { badge: 'bg-red-100 text-red-700',    bar: 'bg-red-400',    text: 'text-red-700' }
  if (daysLeft <= 21) return { badge: 'bg-amber-100 text-amber-700', bar: 'bg-amber-400',  text: 'text-amber-700' }
  return                     { badge: 'bg-gray-100 text-gray-500',   bar: 'bg-gray-300',   text: 'text-gray-500' }
}

const fmtDate = (d: Date) =>
  d.toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })

export default function BeyanTakvimi({ limit }: { limit?: number }) {
  const deadlines = buildDeadlines().slice(0, limit)

  return (
    <div className="space-y-2">
      {deadlines.map((d) => {
        const u = urgency(d.daysLeft)
        return (
          <div key={d.label + d.date.toISOString()} className="flex items-center justify-between bg-white rounded-xl border border-gray-100 px-4 py-3">
            <div className="min-w-0">
              <p className="text-sm font-medium text-gray-800 truncate">{d.label}</p>
              <p className="text-xs text-gray-400 mt-0.5">{d.detail} · Son: {fmtDate(d.date)}</p>
            </div>
            <span className={`ml-3 shrink-0 text-xs font-semibold px-2.5 py-1 rounded-full ${u.badge}`}>
              {d.daysLeft === 0 ? 'Bugün!' : d.daysLeft < 0 ? 'Geçti' : `${d.daysLeft} gün`}
            </span>
          </div>
        )
      })}
    </div>
  )
}
