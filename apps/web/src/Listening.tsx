import { useEffect, useEffectEvent, useMemo, useRef, useState } from 'react'
import { ChevronDown, ChevronLeft, ChevronRight, Headphones, Pause, Play, Repeat, Repeat1, RotateCcw, RotateCw, Shuffle, SkipBack, SkipForward, SlidersHorizontal } from 'lucide-react'
import './Listening.css'

type Lesson = { id: string, source: string, day: string, tracks: string[] }
const key = 'kiku.listening.v1'
const gapMs = 1500
const defaults = { sources: [] as string[], dates: ['', '', ''], order: [] as string[],
  id: '', clip: 0, time: 0, speed: 1, repeat: 0 }

function restore(): typeof defaults {
  try { return { ...defaults, ...JSON.parse(localStorage.getItem(key) || '{}') } }
  catch { return defaults }
}

function playable(a: HTMLAudioElement, url: string) {
  return /\.webm$/i.test(url) && !a.canPlayType('audio/webm; codecs="opus"') ? url + '?mp3=true' : url
}

function clock(seconds: number) {
  return Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0')
}

export default function Listening() {
  const [items, setItems] = useState<Lesson[]>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/listening', { signal: controller.signal }).then(r => {
      if (!r.ok) throw Error()
      return r.json()
    }).then(setItems).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [])
  return <main className="app-shell listen">
    <header className="topbar">
      <a href="/learning" className="brand"><span className="brand-mark">菊</span><span>kiku<span className="brand-light">typing</span></span></a>
      <a href="/questions">Kho câu hỏi</a>
    </header>
    <section>
      {failed ? <button onClick={() => location.reload()}>Không tải được danh sách · Thử lại</button>
        : items ? <Player items={items}/> : 'Đang tải…'}
    </section>
  </main>
}

const weekdays = ['CN','T2','T3','T4','T5','T6','T7']
function weekday(day: string) {
  return day ? weekdays[new Date(day).getUTCDay()] : ''
}

function matches(item: Lesson, sources: string[], [year, month, day, dow]: string[]) {
  return (!sources.length || sources.includes(item.source))
    && (!year || item.day.startsWith(year))
    && (!month || item.day.slice(5,7) === month)
    && (!day || item.day.slice(8) === day)
    && (!dow || weekday(item.day) === dow)
}

function Calendar({ days, parts, change }: {
  days: string[], parts: string[], change: (next: string[]) => void
}) {
  const [year, month, day, dow] = parts
  const latest = days.find(d => d.startsWith(year) && (!month || d.slice(5,7) === month)) || days[0]
  const [y, m] = latest.split('-')
  const prefix = y + '-' + m
  const dates = new Set(days.filter(d => d.startsWith(prefix)))
  const available = new Set([...dates].map(weekday))
  const first = (new Date(prefix + '-01').getUTCDay() + 6) % 7
  const length = new Date(Date.UTC(+y, +m, 0)).getUTCDate()
  const lastYear = +days[0].slice(0,4)
  const years = lastYear - +days[days.length - 1].slice(0,4) + 1
  const months = [...new Set(days.map(d => d.slice(0,7)))]
  const index = months.indexOf(prefix)
  const active = day ? [day,month,year].join('/') : [dow,month,year].filter(Boolean).join(' / ')
  return <div className="calendar">
    <div className="transport calendar-heading">
      <button aria-label="Tháng trước" disabled={index === months.length - 1}
        onClick={() => change([...months[index+1].split('-'), ''])}><ChevronLeft/></button>
      <div className="period-title">
        <span>
          <select aria-label="Tháng" value={m} onChange={e => change([y,e.target.value,''])}>
            {Array.from({length:12}, (_, i) => {
              const value = String(i+1).padStart(2,'0')
              return <option key={value} value={value} disabled={!months.includes(y+'-'+value)}>Tháng {i+1}</option>
            })}
          </select>
          <ChevronDown/>
        </span>
        <span>
          <select aria-label="Năm" value={y} onChange={e => change([e.target.value,'',''])}>
            {Array.from({length:years}, (_, i) => String(lastYear-i)).map(v =>
              <option key={v} disabled={!days.some(d => d.startsWith(v))}>{v}</option>)}
          </select>
          <ChevronDown/>
        </span>
      </div>
      <button aria-label="Tháng sau" disabled={index === 0}
        onClick={() => change([...months[index-1].split('-'), ''])}><ChevronRight/></button>
    </div>
    <div className="calendar-grid">
      {[...weekdays.slice(1), 'CN'].map(w =>
        <button key={w} className="weekday" disabled={!available.has(w)} aria-pressed={dow === w}
          onClick={() => change([y,m,'',dow === w ? '' : w])}>{w}</button>)}
      {Array.from({length}, (_, i) => {
        const date = prefix + '-' + String(i+1).padStart(2,'0')
        const selected = date === parts.slice(0,3).join('-')
        return <button key={date} className="date" style={i === 0 ? {gridColumnStart:first+1} : undefined}
          disabled={!dates.has(date)} aria-pressed={selected || dow === weekday(date)}
          aria-label={weekday(date) + ' ' + date}
          onClick={() => change(selected ? [y,m,''] : date.split('-'))}>{i+1}</button>
      })}
    </div>
    <div className="transport">
      <button aria-pressed={!active} onClick={() => change(['','',''])}>Tất cả</button>
      <button aria-pressed={!!year && !month && !dow} onClick={() => change([y,'',''])}>Cả năm</button>
      <button aria-pressed={!!month && !day && !dow} onClick={() => change([y,m,''])}>Cả tháng</button>
    </div>
  </div>
}

function Filters({ items, sources: selected, dates: parts, apply }: {
  items: Lesson[], sources: string[], dates: string[], apply: (sources: string[], dates: string[]) => void
}) {
  const options = [...new Set(items.map(x => x.source))].sort()
  const days = [...new Set(items.filter(x => x.day && (!selected.length || selected.includes(x.source)))
    .map(x => x.day))].sort().reverse()
  const count = items.filter(x => matches(x, selected, parts)).length
  function reset(next: string[]) {
    apply(next, ['', '', ''])
  }
  function setParts(next: string[]) {
    apply(selected, next)
  }
  return <aside id="listening-filters" className="filter-panel" aria-label="Bộ lọc">
    <div className="transport">
      <strong><SlidersHorizontal size={17}/> Bộ lọc · {count} bài</strong>
      <button onClick={() => reset([])}>Đặt lại</button>
    </div>
    <div className="filter-body">
      <details className="source-card">
        <summary>Nguồn · {selected.length ? `${selected.length} đã chọn` : 'Tất cả'}</summary>
        <div className="sources">
          {options.map(source => <label key={source}><input type="checkbox" checked={selected.includes(source)}
            onChange={() => reset(selected.includes(source) ? selected.filter(s => s !== source) : [...selected, source])}/>
            {source || 'Không rõ nguồn'}</label>)}
        </div>
      </details>
      {days.length ? <Calendar days={days} parts={parts} change={setParts}/>
        : <p>Nguồn này chưa có thông tin ngày.</p>}
    </div>
  </aside>
}

function Estimate({ queue, speed }: { queue: Lesson[], speed: number }) {
  const [durations, setDurations] = useState<Record<string, number>>()
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/listening/durations', { signal: controller.signal }).then(response => {
      if (!response.ok) throw Error()
      return response.json()
    }).then(setDurations).catch(() => {
      if (!controller.signal.aborted) setDurations({})
    })
    return () => controller.abort()
  }, [])
  const tracks = useMemo(() => queue.flatMap(item => item.tracks), [queue])
  const known = tracks.filter(url => durations?.[url])
  const loading = !durations
  const gaps = (queue.length - 1) * gapMs / 1000
  const seconds = Math.round(known.reduce((sum,url) => sum + (durations?.[url] ?? 0), 0) / speed + gaps)
  const total = [Math.floor(seconds/3600), Math.floor(seconds/60)%60, seconds%60]
    .map(n => String(n).padStart(2,'0')).join(':')
  return <div className="estimate">
    <div><strong>Thời gian nghe ước tính</strong><br/>{queue.length} bài · 1 lượt · {speed}×</div>
    <output>{loading ? 'Đang tính…' : !known.length ? 'Chưa rõ' : total}</output>
    {!loading && known.length < tracks.length && <span>Chưa tính {tracks.length-known.length} đoạn thiếu thời lượng.</span>}
  </div>
}

function Player({ items }: { items: Lesson[] }) {
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [prefs, setPrefs] = useState(restore)
  const { sources, dates, order, speed, repeat } = prefs
  const filtered = useMemo(() => items.filter(x => matches(x, sources, dates)), [items, sources, dates])
  const queue = order.length ? [...filtered] : filtered
  if (order.length) {
    const rank = new Map(order.map((id, i) => [id, i]))
    queue.sort((a,b) => (rank.get(a.id) ?? Infinity) - (rank.get(b.id) ?? Infinity))
  }
  const index = Math.max(0, queue.findIndex(x => x.id === prefs.id))
  const lesson = queue[index]
  const clip = lesson?.id === prefs.id && lesson.tracks[prefs.clip] ? prefs.clip : 0
  const audio = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const active = playing || waiting
  const [error, setError] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const [duration, setDuration] = useState(0)
  const offset = useRef(lesson?.id === prefs.id && clip === prefs.clip ? prefs.time : 0)
  const resume = useRef(false)

  useEffect(() => {
    if (!lesson) return
    const a = audio.current!
    const url = playable(a, lesson.tracks[clip])
    if (a.getAttribute('src') !== url) a.src = url
    function save() {
      try {
        localStorage.setItem(key, JSON.stringify({ ...prefs, id: lesson.id, clip,
          time: a.readyState ? a.currentTime : Math.max(0, offset.current) }))
      } catch { /* Playback also works with storage disabled. */ }
    }
    save()
    a.addEventListener('timeupdate', save)
    window.addEventListener('pagehide', save)
    return () => {
      a.removeEventListener('timeupdate', save)
      window.removeEventListener('pagehide', save)
    }
  }, [prefs, lesson, clip])

  const startNext = useEffectEvent(() => play())
  useEffect(() => {
    if (!waiting) return
    const timer = window.setTimeout(startNext, gapMs)
    return () => clearTimeout(timer)
  }, [waiting])

  function pause() {
    setWaiting(false)
    audio.current?.pause()
  }

  function play() {
    setWaiting(false)
    const a = audio.current!
    setError('')
    a.playbackRate = speed
    a.play().catch(e => {
      if (e.name !== 'AbortError') setError('Không phát được âm thanh. Hãy thử lại hoặc chuyển bài.')
    })
  }

  function move(i: number, segment = 0, time = 0, start = true) {
    const a = audio.current!
    pause()
    offset.current = time
    resume.current = start
    setElapsed(0)
    setDuration(0)
    setError('')
    setPrefs({ ...prefs, id: queue[i].id, clip: segment })
    // Repeated filenames must start again even when React sees the same URL.
    a.src = playable(a, queue[i].tracks[segment])
    if (start && time === 0) play()
  }
  function skip(delta: number) {
    move((index + delta + queue.length) % queue.length)
  }
  function ended() {
    if (clip + 1 < lesson.tracks.length) move(index, clip + 1)
    else if (repeat === 1) move(index)
    else if (index + 1 < queue.length || repeat === 2) {
      // Load the next card during the gap so network latency can overlap it.
      move((index + 1) % queue.length, 0, 0, false)
      setWaiting(true)
    }
    else move(0, 0, 0, false)
  }
  function seek(time: number, start: boolean) {
    const a = audio.current!
    if (!Number.isFinite(a.duration)) return
    if (time < 0 && clip) return move(index, clip - 1, time, start)
    if (time >= a.duration && clip + 1 < lesson.tracks.length)
      return move(index, clip + 1, time - a.duration, start)
    a.currentTime = Math.max(0, Math.min(time, a.duration))
  }
  function ready() {
    const a = audio.current!
    a.playbackRate = speed
    setDuration(Number.isFinite(a.duration) ? a.duration : 0)
    const time = offset.current
    const start = resume.current
    offset.current = 0
    resume.current = false
    if (time) {
      seek(time < 0 ? a.duration + time : time, start)
      if (start && a.readyState) play()
    }
  }
  function jump(seconds: number) {
    const a = audio.current!
    seek(a.currentTime + seconds, !a.paused)
  }
  useEffect(() => {
    if (!lesson || !navigator.mediaSession) return
    const session = navigator.mediaSession
    if ('MediaMetadata' in window) Object.assign(session, {
      metadata: new MediaMetadata({ title: lesson.source || 'Bài ' + (index + 1), artist: 'KikuTyping' })
    })
  }, [lesson, index])

  useEffect(() => {
    if (!lesson || !navigator.mediaSession) return
    const session = navigator.mediaSession
    const actions: Partial<Record<MediaSessionAction, () => void>> = {
      play, pause, nexttrack: () => skip(1),
      previoustrack: () => skip(-1), seekbackward: () => jump(-10), seekforward: () => jump(10),
    }
    const keys = Object.keys(actions) as MediaSessionAction[]
    for (const action of keys) {
      try { session.setActionHandler(action, actions[action]!) } catch { /* Unsupported device action */ }
    }
    return () => {
      for (const action of keys) {
        try { session.setActionHandler(action, null) } catch { /* Unsupported device action */ }
      }
    }
  })

  function filter(next: string[], parts = ['', '', '']) {
    if (lesson && matches(lesson, next, parts)) {
      setPrefs({ ...prefs, id: lesson.id, sources: next, dates: parts })
      return
    }
    pause()
    audio.current?.removeAttribute('src')
    offset.current = 0
    resume.current = false
    setElapsed(0)
    setDuration(0)
    setError('')
    setPrefs({ ...prefs, sources: next, dates: parts, id: '', clip: 0, order: [], time: 0 })
  }
  function shuffle() {
    const ids = queue.map(x => x.id).filter(id => id !== lesson.id)
    for (let i = ids.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1))
      ;[ids[i], ids[j]] = [ids[j], ids[i]]
    }
    setPrefs({ ...prefs, id: lesson.id, order: order.length ? [] : [lesson.id, ...ids] })
  }
  const modes = ['Tắt lặp', 'Lặp bài', 'Lặp tất cả']
  return <>
    <div className="listen-heading">
      <h1><Headphones/> Listening Only</h1>
      <button className="filter-toggle" aria-expanded={filtersOpen} aria-controls="listening-filters"
        onClick={() => setFiltersOpen(open => !open)}>
        <SlidersHorizontal size={17}/> Bộ lọc
        {(sources.length > 0 || dates.some(Boolean)) && <span aria-label="Đang lọc"/>}
      </button>
    </div>
    {!lesson ? <p>Không có bài nghe. <button onClick={() => filter([])}>Xóa bộ lọc</button></p> :
      <article>
        <audio ref={audio} preload="auto"
          onLoadedMetadata={ready} onEnded={ended} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
          onTimeUpdate={e => setElapsed(e.currentTarget.currentTime)}
          onError={() => setError('Không tải được âm thanh. Hãy thử lại hoặc chuyển bài.')}/>
        <small>BÀI {index + 1} / {queue.length}</small>
        <h2>{lesson.source || 'Không rõ nguồn'}</h2>
        <p>{[lesson.day, 'Đoạn ' + (clip + 1) + ' / ' + lesson.tracks.length].filter(Boolean).join(' · ')}</p>
        <input type="range" aria-label="Vị trí trong đoạn" min="0" max={duration} step="0.1" value={elapsed}
          onChange={e => seek(+e.target.value, playing)}/>
        <div className="transport"><span>{clock(elapsed)}</span><span>{clock(duration)}</span></div>
        <div className="transport controls">
          <button aria-label="Bài trước" onClick={() => skip(-1)}><SkipBack/></button>
          <button aria-label="Lùi 10 giây" onClick={() => jump(-10)}><RotateCcw/>10</button>
          <button className="toggle" aria-label={active ? 'Tạm dừng' : 'Phát'} onClick={active ? pause : play}>
            {active ? <Pause/> : <Play/>}</button>
          <button aria-label="Tiến 10 giây" onClick={() => jump(10)}>10<RotateCw/></button>
          <button aria-label="Bài sau" onClick={() => skip(1)}><SkipForward/></button>
        </div>
        <div className="transport">
          <button aria-pressed={!!order.length} onClick={shuffle}><Shuffle/>Trộn</button>
          <button aria-pressed={!!repeat} onClick={() => setPrefs({...prefs, repeat:(repeat+1)%3})}>
            {repeat === 1 ? <Repeat1/> : <Repeat/>}{modes[repeat]}</button>
          <select aria-label="Tốc độ" value={speed} onChange={e => {
            audio.current!.playbackRate = +e.target.value
            setPrefs({...prefs, speed:+e.target.value})
          }}>{[0.5,0.75,1,1.25,1.5,1.75,2].map(v => <option key={v} value={v}>{v}×</option>)}</select>
        </div>
        {error && <p role="alert">{error}</p>}
        <Estimate queue={filtered} speed={speed}/>
      </article>}
    {filtersOpen && <Filters items={items} sources={sources} dates={dates} apply={filter}/>}
  </>
}
