import { Dictation } from './Dictation'
import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { ArrowLeft, ArrowRight, CornerDownLeft, AudioLines, Check, ChevronDown, RotateCcw, Volume2 } from 'lucide-react'
import './App.css'
import { Hint, type HintBlock } from './Hint'

const selections = [
  ['random', 'Ngẫu nhiên'],
  ['newest', 'Mới nhất trước'],
  ['oldest', 'Cũ nhất trước'],
  ['unseen', 'Chỉ câu chưa học'],
  ['wrong', 'Sai ở lần gần nhất'],
  ['review', 'Lâu chưa ôn nhất'],
]

type Card = {
  display?: VideoDisplay | null
  note_id: string
  expression: string
  reading: string
  hint?: HintBlock[] | null
  meaning: string
  sentence: string
  image_url: string | null
  audio_url: string | null
  audio_urls?: string[]
}

type VideoDisplay = {
  terms?: string[]
  lines: { text: string; status: string; reading: string }[][]
  words: { word: string; definition: string }[]
}

function markedLines(display: VideoDisplay, answer: SubmittedAnswer) {
  let offset = 0
  const diff = answer.correct ? [] : answer.diff
  function extras(nodes: ReactNode[]) {
    while (diff[offset]?.status === 'extra') {
      const token = diff[offset++]
      nodes.push(<del key={offset} title="Gõ thừa">{token.character}</del>)
    }
  }
  return display.lines.map((line, i) => line.map(({ text, status, reading }, j) => {
    const nodes: ReactNode[] = []
    for (const char of text.normalize('NFC')) {
      if (answer.mode === 'sentence' && !sentenceText(char)) {
        nodes.push(char)
        continue
      }
      extras(nodes)
      const token = diff[offset++]
      if (token?.status === 'wrong' || token?.status === 'missing') {
        const hint = token.status === 'missing' ? 'Gõ thiếu' : `Bạn đã gõ: ${token.character}`
        nodes.push(<mark key={offset} className={token.status} title={hint}>{char}</mark>)
      } else nodes.push(char)
    }
    if (i === display.lines.length - 1 && j === line.length - 1) extras(nodes)
    return <span key={j} data-status={status}>
      {reading ? <ruby>{nodes}<rt>{reading}</rt></ruby> : nodes}
    </span>
  }))
}

function Subtitle({ display, answer }: { display: VideoDisplay; answer: SubmittedAnswer }) {
  const mistakes = new Set(answer.diff.map(token => token.status))
  const statuses = new Set(display.lines.flatMap(line => line.map(part => part.status)))
  return <div className="subtitle-card">
    <div className="subtitle-lines" lang="ja">
      {markedLines(display, answer).map((line, i) => <div key={i}>{line}</div>)}
    </div>
    <div className="answer-legend">
      {!answer.correct && <div className="mistake-key">
        {mistakes.has('wrong') && <mark className="wrong">Sai</mark>}
        {mistakes.has('missing') && <mark className="missing">Thiếu</mark>}
        {mistakes.has('extra') && <del>Thừa</del>}
      </div>}
      <div className="subtitle-key">
        {statuses.has('new') && <span data-status="new">Chưa biết</span>}
        {statuses.has('learning') && <span data-status="learning">Đang học</span>}
        {statuses.has('remembered') && <span data-status="remembered">Đã học</span>}
        {statuses.has('ignored') && <span data-status="ignored">Bỏ qua</span>}
      </div>
    </div>
    {!!display.words.length && <section className="unknown-words">
      <h3>Từ chưa biết</h3>
      <div lang="ja">
        {display.words.map(({ word, definition }) => definition ? (
          <details key={word}>
            <summary>{word}</summary>
            <div>{definition}</div>
          </details>
        ) : <span key={word}>{word}</span>)}
      </div>
    </section>}
  </div>
}

type PracticeSession = {
  id: string
  deck_name: string
  cards: Card[]
  revision?: number
  test?: boolean
  answers?: [number,string,string,number,MatchMode][]
}

type MatchMode = 'hiragana' | 'kanji' | 'sentence'

function sentenceText(text: string) {
  return text.normalize('NFC').replace(/[\s\p{P}☎♪♫]/gu, '')
}
type DiffStatus = 'correct' | 'wrong' | 'missing' | 'extra'

type DiffToken = {
  character: string
  status: DiffStatus
}

function feedbackLines(diff: DiffToken[], display?: VideoDisplay | null) {
  if (!display?.lines.length) return [diff]
  let offset = 0
  return display.lines.map((line, index) => {
    const start = offset
    let length = Array.from(sentenceText(line.map(part => part.text).join(''))).length
    while (offset < diff.length && length > 0) {
      if (diff[offset++].status !== 'extra') length--
    }
    return diff.slice(start, index === display.lines.length - 1 ? undefined : offset)
  })
}

type SubmittedAnswer = {
  typed: string
  expected: string
  correct: boolean
  mode: MatchMode
  diff: DiffToken[]
}

function gradeAnswer(expectedText: string, actualText: string): DiffToken[] {
  const expected = Array.from(expectedText.normalize('NFC'))
  const actual = Array.from(actualText.normalize('NFC'))
  const costs = Array.from({ length: expected.length + 1 }, () =>
    Array<number>(actual.length + 1).fill(0),
  )

  for (let i = expected.length; i >= 0; i -= 1) costs[i][actual.length] = expected.length - i
  for (let j = actual.length; j >= 0; j -= 1) costs[expected.length][j] = actual.length - j

  for (let i = expected.length - 1; i >= 0; i -= 1) {
    for (let j = actual.length - 1; j >= 0; j -= 1) {
      costs[i][j] = expected[i] === actual[j]
        ? costs[i + 1][j + 1]
        : 1 + Math.min(costs[i + 1][j + 1], costs[i + 1][j], costs[i][j + 1])
    }
  }

  const diff: DiffToken[] = []
  let i = 0
  let j = 0
  while (i < expected.length || j < actual.length) {
    if (i < expected.length && j < actual.length && expected[i] === actual[j]) {
      diff.push({ character: actual[j], status: 'correct' })
      i += 1
      j += 1
    } else if (j < actual.length && costs[i][j] === 1 + costs[i][j + 1]) {
      diff.push({ character: actual[j], status: 'extra' })
      j += 1
    } else if (i < expected.length && costs[i][j] === 1 + costs[i + 1][j]) {
      diff.push({ character: expected[i], status: 'missing' })
      i += 1
    } else {
      diff.push({ character: actual[j], status: 'wrong' })
      i += 1
      j += 1
    }
  }

  return diff
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-Kiku': '1',
      ...options?.headers,
    },
  })

  if (response.status === 401) location.assign('/login')
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(body?.detail ?? `Request failed (${response.status})`)
  }

  return response.json() as Promise<T>
}

function shuffledWords(card: Card) {
  const segmenter = Intl.Segmenter && new Intl.Segmenter('ja', { granularity: 'word' })
  const split = (text: string) => segmenter
    ? Array.from(segmenter.segment(text), part => sentenceText(part.segment)).filter(Boolean)
    : Array.from(sentenceText(text))
  const marked = card.display?.lines.flat().filter(part => part.status).map(part => part.text) ?? []
  const terms = [...new Set([...(card.display?.terms ?? []), ...marked].map(sentenceText).filter(Boolean))]
    .sort((a, b) => b.length - a.length)
  const target = sentenceText(card.expression)
  let words: string[] = []
  let start = 0
  for (let i = 0; i < target.length;) {
    const term = terms.find(word => target.startsWith(word, i))
    if (!term) {
      i++
      continue
    }
    words.push(...split(target.slice(start, i)), term)
    i += term.length
    start = i
  }
  words.push(...split(target.slice(start)))
  if (words.length < 2) words = split(card.expression)
  if (words.length < 2) words = Array.from(target)
  for (let i = words.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[words[i], words[j]] = [words[j], words[i]]
  }
  if (words.length > 1 && words.join('') === target) words.push(words.shift()!)
  return words
}

function App() {
  const [assemble, setAssemble] = useState(false)
  const [boards, setBoards] = useState<Record<string, { words: string[], picks: number[] }>>({})
  const [resume,setResume] = useState<PracticeSession | null>(null)
  useEffect(() => {
    request<PracticeSession | null>('/api/resume').then(setResume).catch(() => {})
  }, [])
  const [decks, setDecks] = useState<string[]>([])
  const [deckName, setDeckName] = useState('')
  const [session, setSession] = useState<PracticeSession | null>(null)
  const [sessionIndex, setSessionIndex] = useState(0)
  const [answers, setAnswers] = useState<Array<SubmittedAnswer | null>>([])
  const [selection, setSelection] = useState('random')
  const [limit, setLimit] = useState(20)
  const [test, setTest] = useState(false)
  const [drafts, setDrafts] = useState<string[]>([])
  const [retrying, setRetrying] = useState(false)
  const [revealed, setRevealed] = useState(false)

  const setAnswer = (value: string) => {
    setDrafts(previous => {
      const next = [...previous]
      next[sessionIndex] = value
      return next
    })
  }
  const [preferredMode, setMode] = useState<'hiragana' | 'kanji'>('hiragana')
  const [speed, setSpeed] = useState(1)
  const prefRevision = useRef(0)
  useEffect(() => {
    request<{revision:number, speed?:number, mode?:'hiragana'|'kanji'}>('/api/preferences').then(p => {
      prefRevision.current = p.revision
      if (p.speed) setSpeed(p.speed)
      if (p.mode) setMode(p.mode)
    }).catch(() => {})
  }, [])
  const [loadingDecks, setLoadingDecks] = useState(true)
  const [deckRefresh, setDeckRefresh] = useState(0)
  const [starting, setStarting] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [serverConnected, setServerConnected] = useState(false)
  const [error, setError] = useState('')
  const [audioNotice, setAudioNotice] = useState('')
  const [isComposing, setIsComposing] = useState(false)
  const audioRef = useRef<HTMLAudioElement>(null)
  const [dictating, setDictating] = useState(false)
  const changeMic = useCallback((busy: boolean) => {
    if (busy) audioRef.current?.pause()
    setDictating(busy)
  }, [])
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const nextButtonRef = useRef<HTMLButtonElement>(null)
  const replay = useRef<() => void>(() => {})
  const [clip, setClip] = useState(1)


  function savePreferences(rate:number, matching:'hiragana'|'kanji') {
    setMode(matching)
    setSpeed(rate)
    request<{revision:number}>('/api/preferences', {
      method:'POST',body:JSON.stringify({revision:prefRevision.current,speed:rate,mode:matching})
    }).then(p => {prefRevision.current=p.revision}).catch(e=>setError(e.message))
  }
  function restore(previous: PracticeSession) {
    const saved: (SubmittedAnswer|null)[] = Array(previous.cards.length).fill(null)
    for (const [index,typed,expected,correct,mode] of previous.answers ?? []) {
      const normalize = (s:string) => mode === 'sentence' ? sentenceText(s) : s
      saved[index-1] = { typed, expected, correct: !!correct, mode, diff:gradeAnswer(normalize(expected),normalize(typed)) }
    }
    setTest(!!previous.test)
    setDeckName(previous.deck_name)
    setSession(previous)
    setAnswers(saved)
    setDrafts(saved.map(a=>a?.typed ?? ''))
    setSessionIndex(Math.max(0,saved.indexOf(null)))
    setResume(null)
  }
  const activeCard = session?.cards[sessionIndex] ?? null
  const mode: MatchMode = activeCard && !activeCard.reading ? 'sentence' : preferredMode
  const boardKey = session?.id + '-' + sessionIndex
  const tiles = assemble && mode === 'sentence'
  const board = boards[boardKey]
  const answer = tiles ? board?.picks.map(i => board.words[i]).join('') ?? '' : drafts[sessionIndex] ?? ''
  function pick(picks: number[]) {
    setBoards(prev => ({ ...prev, [boardKey]: { ...board, picks } }))
  }
  if (tiles && activeCard && !board) {
    setBoards({ ...boards, [boardKey]: { words: shuffledWords(activeCard), picks: [] } })
  }
  const lastAttempt = answers[sessionIndex] ?? null
  const submittedAnswer = retrying ? null : lastAttempt
  const sessionFinished = session !== null && sessionIndex >= session.cards.length
  const completedCount = answers.filter((item) => item !== null).length
  const allDone = !!session && completedCount === session.cards.length
  const blind = test && !allDone
  const showSolution = !blind && (submittedAnswer?.correct || revealed || test)
  const correctCount = answers.filter((item) => item?.correct).length
  const accuracy = completedCount === 0 ? 0 : Math.round((correctCount / completedCount) * 100)

  useEffect(() => {
    let active = true
    request<{ decks: string[] }>('/api/decks')
      .then(({ decks: availableDecks }) => {
        if (!active) return
        setServerConnected(true)
        setDecks(availableDecks)
        setDeckName(current => availableDecks.includes(current) ? current : availableDecks.includes('Video') ? 'Video' : availableDecks[0] ?? '')
      })
      .catch((cause: unknown) => {
        if (active) {
          setServerConnected(false)
          setError(cause instanceof Error ? cause.message : 'Không thể kết nối máy chủ.')
        }
      })
      .finally(() => {
        if (active) setLoadingDecks(false)
      })

    return () => {
      active = false
    }
  }, [deckRefresh])

  useEffect(() => {
    if (!activeCard) return
    inputRef.current?.focus()

    const player = audioRef.current
    if (!player || !activeCard.audio_url) return
    const tracks = activeCard.audio_urls?.length ? activeCard.audio_urls : [activeCard.audio_url]
    let index = 0
    let generation = 0
    let fallback = false

    function start(position: number, mp3 = false) {
      if (!player || position >= tracks.length) return
      const current = ++generation
      index = position
      setClip(index + 1)
      const url = tracks[index]
      fallback = mp3 || (/\.webm$/i.test(url) && !player.canPlayType('audio/webm; codecs="opus"'))
      player.src = url + (fallback ? '?mp3=true' : '')
      player.playbackRate = player.defaultPlaybackRate
      player.play().catch(error => {
        if (current !== generation || error.name === 'AbortError' || player.error) return
        setAudioNotice('Nhấn Replay để nghe lại.')
      })
    }

    player.onended = () => start(index + 1)
    player.onerror = () => {
      if (!fallback && /\.webm$/i.test(tracks[index])) {
        start(index, true)
        return
      }
      setAudioNotice('Không phát được đoạn ' + (index + 1) + '/' + tracks.length)
      start(index + 1)
    }
    replay.current = () => {
      setAudioNotice('')
      start(0)
    }
    start(0)
    return () => {
      generation++
      replay.current = () => {}
      player.onended = player.onerror = null
      player.pause()
      player.removeAttribute('src')
      player.load()
    }
  }, [activeCard])

  useEffect(() => {
    if (submittedAnswer) nextButtonRef.current?.focus()
    else inputRef.current?.focus()
  }, [submittedAnswer])

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.defaultPlaybackRate = speed
      audioRef.current.playbackRate = speed
    }
  }, [speed, activeCard])

  const startSession = useCallback(async () => {
    if (!deckName || starting) return
    setError('')
    setDrafts([])
    setBoards({})
    setRetrying(false)
    setRevealed(false)
    setAudioNotice('')
    setStarting(true)
    try {
      const newSession = await request<PracticeSession>('/api/sessions', {
        method: 'POST',
        body: JSON.stringify({ deck_name: deckName, test, selection, limit }),
      })
      setResume(null)
      setSession(newSession)
      setSessionIndex(0)
      setAnswers(Array(newSession.cards.length).fill(null))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not start a practice session.')
    } finally {
      setStarting(false)
    }
  }, [deckName, starting, test, selection, limit])

  const submitAnswer = useCallback(async () => {
    if (!session || !activeCard || submittedAnswer || submitting) return
    const expected = mode === 'hiragana' ? activeCard.reading : activeCard.expression
    const target = mode === 'sentence' ? sentenceText(expected) : expected
    const typed = mode === 'sentence' ? sentenceText(answer) : answer
    const diff = gradeAnswer(target, typed)
    const isCorrect = typed.normalize('NFC').trim() === target.normalize('NFC').trim()
    setError('')
    setSubmitting(true)

    try {
      await request(`/api/sessions/${session.id}/answers`, {
        method: 'POST',
        body: JSON.stringify({
          revision: session.revision ?? 0,
          question_index: sessionIndex + 1,
          note_id: activeCard.note_id,
          matching_mode: mode,
          submitted_text: answer,
          expected_text: expected,
          is_correct: isCorrect,
        }),
      })
      setRetrying(false)
      setRevealed(false)
      setSession({...session, revision:(session.revision ?? 0)+1})
      setAnswers((previous) => {
        const next = [...previous]
        next[sessionIndex] = { typed: answer, expected, correct: isCorrect, mode, diff }
        return next
      })
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not save your answer.')
    } finally {
      setSubmitting(false)
    }
  }, [activeCard, answer, mode, session, sessionIndex, submittedAnswer, submitting])

  const goTo = (index: number) => {
    if (submitting || index === sessionIndex) return
    setRetrying(false)
    setRevealed(false)
    setError('')
    setIsComposing(false)
    setAudioNotice('')
    setSessionIndex(index)
  }

  const advance = () => {
    if (!session) return
    if (allDone) return goTo(session.cards.length)
    const next = answers.findIndex((item, index) => !item && index > sessionIndex)
    goTo(next < 0 ? answers.indexOf(null) : next)
  }

  const handleEnter = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== 'Enter' || isComposing || event.nativeEvent.isComposing || event.nativeEvent.keyCode === 229) return
    // Shift+Enter uses native textarea editing, including undo.
    if (event.shiftKey && !event.altKey && !event.metaKey) return
    event.preventDefault()
    if (event.altKey || event.metaKey) {
      const field = event.currentTarget
      field.setRangeText('\n', field.selectionStart, field.selectionEnd, 'end')
      setAnswer(field.value)
      return
    }
    if (!event.repeat) void submitAnswer()
  }

  const playAudio = () => replay.current()

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/learning" aria-label="Kiku home">
          <span className="brand-mark">菊</span>
          <span>kiku<span className="brand-light">typing</span></span>
        </a>
        <div className="connection-status">
          <a href="/questions">Kho câu hỏi</a>
          <span className={`status-dot ${serverConnected ? 'is-online' : ''}`} />
          <a href="/admin">Quản lý</a>
        </div>
      </header>

      <section className="practice-wrap">
        <div className="session-toolbar">
          <div className="deck-select-wrap">
            <span className="eyebrow">DECK</span>
            <span className="select-shell">
              <select
                aria-label="Choose deck"
                value={deckName}
                title={deckName}
                onChange={(event) => {
                  if (session && !sessionFinished && !window.confirm('End this session and switch decks? Submitted answers are saved.')) return
                  setDeckName(event.target.value)
                  setSession(null)
                  setSessionIndex(0)
                  setAnswers([])
                  setDrafts([])
                  setError('')
                }}
                disabled={loadingDecks || decks.length === 0 || starting || submitting}
              >
                {decks.length === 0 && <option value="">No decks available</option>}
                {decks.map((deck) => <option key={deck} value={deck}>{deck}</option>)}
              </select>
              <button type="button" aria-label="Refresh decks" title="Refresh decks"
                disabled={loadingDecks || starting || session !== null}
                onClick={() => {
                  setLoadingDecks(true)
                  setError('')
                  setDeckRefresh(value => value + 1)
                }}>
                <RotateCcw size={15} />
              </button>
            </span>
          </div>

          {!session || mode === 'sentence' ? (
            <div className="mode-control" aria-label="Session mode">
              {['Học', 'Test'].map((name, index) => (
                <button key={name} type="button" disabled={!!session || starting}
                  className={test === Boolean(index) ? 'mode-button active' : 'mode-button'}
                  aria-pressed={test === Boolean(index)} onClick={() => setTest(Boolean(index))}>
                  {name}
                </button>
              ))}
            </div>
          ) : (
          <div className="mode-control" aria-label="Matching mode">
            <button
              type="button"
              className={mode === 'hiragana' ? 'mode-button active' : 'mode-button'}
              onClick={() => savePreferences(speed,'hiragana')}
              aria-pressed={mode === 'hiragana'}
            >
              Hiragana
            </button>
            <button
              type="button"
              className={mode === 'kanji' ? 'mode-button active' : 'mode-button'}
              onClick={() => savePreferences(speed,'kanji')}
              aria-pressed={mode === 'kanji'}
            >
              Kanji
            </button>
          </div>
          )}
        </div>

        {error && <div className="error-banner" role="alert">{error}</div>}

        {!session && (
          <section className="welcome-panel">
            <span className="eyebrow">LISTEN · TYPE · LEARN</span>
            <h1>Find your rhythm<br />in Japanese.</h1>
            <p>{test ? 'Làm đủ các câu để xem điểm và đáp án. Mỗi câu chỉ nộp một lần.' : 'Nghe và thử lại từng câu. Chọn số để chuyển câu bất cứ lúc nào.'}</p>
            <fieldset className="session-options" disabled={starting}>
              <label>
                <span>Chọn câu</span>
                <span className="selection-field">
                  <select value={selection} onChange={event => {
                    setSelection(event.target.value)
                    setError('')
                  }}>
                    {selections.map(([id, label]) => <option value={id} key={id}>{label}</option>)}
                  </select>
                  <ChevronDown size={15} aria-hidden="true" />
                </span>
              </label>
              <div>
                <span>Số câu tối đa</span>
                <div className="session-limits" role="group" aria-label="Số câu tối đa">
                  {[5, 10, 15, 20].map(size => <button type="button" key={size}
                    aria-pressed={limit === size} onClick={() => setLimit(size)}>{size}</button>)}
                </div>
              </div>
              <div className="answer-options">
                <span id="answer-style">Cách trả lời câu thoại</span>
                <div className="session-limits" role="group" aria-labelledby="answer-style">
                  <button type="button" aria-pressed={!assemble} onClick={() => setAssemble(false)}>Gõ / Nói</button>
                  <button type="button" aria-pressed={assemble} onClick={() => setAssemble(true)}>Ghép thẻ</button>
                </div>
              </div>
            </fieldset>
            <button
              type="button"
              className="primary-button"
              disabled={loadingDecks || decks.length === 0 || starting}
              onClick={() => void startSession()}
            >
              {starting ? 'Preparing session…' : loadingDecks ? 'Connecting…' : 'Start session'}
              {!starting && <span aria-hidden="true">→</span>}
            </button>
            {resume && <button className="review-link" onClick={()=>restore(resume)}>Tiếp tục · {resume.deck_name}</button>}
            <div className="welcome-foot">
              <span><AudioLines size={14} /> Âm thanh từ máy chủ</span>

            </div>
          </section>
        )}

        {session && !sessionFinished && activeCard && (
          <section className="practice-panel">
            <div className="progress-row">
              <span className="eyebrow">ĐÃ NỘP</span>
              <span className="progress-count"><strong>{completedCount}</strong> / {session.cards.length}</span>
            </div>
            <div
              className="progress-track"
              role="progressbar"
              aria-label="Session progress"
              aria-valuenow={completedCount}
              aria-valuemin={0}
              aria-valuemax={session.cards.length}
            >
              <span style={{ width: `${(completedCount / session.cards.length) * 100}%` }} />
            </div>

            <nav className="questions" aria-label="Chọn câu">
              {session.cards.map((card, index) => {
                const saved = answers[index]
                const state = saved ? (blind ? 'saved' : saved.correct ? 'right' : 'miss') : (drafts[index] || boards[session.id + '-' + index]?.picks.length) ? 'draft' : ''
                return <button type="button" key={card.note_id} className={state}
                  disabled={submitting} aria-current={sessionIndex === index ? 'step' : undefined}
                  onClick={() => goTo(index)}>{index + 1}</button>
              })}
            </nav>
            <div className="listening-prompt">
              {activeCard.image_url ? (
                <img className="video-frame" key={activeCard.note_id} alt="Cảnh trong video"
                  src={activeCard.image_url} onError={event => { event.currentTarget.hidden = true }} />
              ) : <div className="sound-orb"><AudioLines size={26} /></div>}
              <p>Câu {sessionIndex + 1} · {tiles ? 'Nghe rồi ghép thẻ theo thứ tự' : mode === 'sentence' ? 'Nghe rồi gõ hoặc nói lại câu thoại' : mode}</p>
              <audio ref={audioRef} preload="auto" />
              <div className="audio-controls">
                <button type="button" className="replay-button" onClick={playAudio} disabled={dictating || !activeCard.audio_url}>
                  <Volume2 size={18} /> Replay{(activeCard.audio_urls?.length ?? 0) > 1 && ` ${clip}/${activeCard.audio_urls?.length}`}
                </button>
                <label className="speed-select">
                  <span className="sr-only">Playback speed</span>
                  <select value={speed} onChange={(event) => savePreferences(Number(event.target.value),preferredMode)}>
                    {[0.75, 1, 1.25, 1.5].map((rate) => (
                      <option key={rate} value={rate}>{rate}×</option>
                    ))}
                  </select>
                  <ChevronDown size={16} aria-hidden="true" />
                </label>
              </div>
              {(activeCard.audio_url ? audioNotice : 'This note does not have an audio file.') && (
                <span className="audio-notice" role="status">
                  {activeCard.audio_url ? audioNotice : 'This note does not have an audio file.'}
                </span>
              )}
            </div>

            {lastAttempt && !blind && !showSolution && (
              <div className="feedback" role="status" lang="ja">
                {feedbackLines(lastAttempt.diff, activeCard.display).map((line, i) => (
                  <div className="diff-line" key={i}>{line.map((token, index) => (
                  <span className={token.status === 'correct' ? 'matched' : 'masked'} key={index}>
                    {token.status === 'correct' ? token.character : '*'}
                  </span>
                  ))}</div>
                ))}
              </div>
            )}
            {!submittedAnswer && mode === 'sentence' && <div className="mode-control">
              <button className={tiles ? 'mode-button' : 'mode-button active'} disabled={dictating || submitting}
                aria-pressed={!tiles} onClick={() => setAssemble(false)}>Gõ / Nói</button>
              <button className={tiles ? 'mode-button active' : 'mode-button'} disabled={dictating || submitting}
                aria-pressed={tiles} onClick={() => setAssemble(true)}>Ghép thẻ</button>
            </div>}
            {!submittedAnswer && tiles && board && <section className="tiles">
              <div lang="ja" aria-label="Câu đã ghép" aria-live="polite">
                {!board.picks.length && <small lang="vi">Chọn thẻ bên dưới để ghép câu</small>}
                {board.picks.map((id, i) => <button key={id} disabled={submitting}
                  onClick={() => pick(board.picks.filter((_, j) => j !== i))}>{board.words[id]}</button>)}
              </div>
              <footer>Chạm thẻ đã ghép để gỡ · {board.picks.length}/{board.words.length}
                <button disabled={!board.picks.length || submitting} onClick={() => pick([])}>Gỡ hết</button>
              </footer>
              <div lang="ja" aria-label="Thẻ từ">
                {board.words.map((word, id) => <button key={id} disabled={submitting || board.picks.includes(id)}
                  onClick={() => pick([...board.picks, id])}>{word}</button>)}
              </div>
            </section>}
            {!submittedAnswer && !tiles && (
              <div className="answer-box">
                <textarea
                  rows={Math.min(7, answer.split('\n').length)}
                  aria-describedby="typing-shortcuts"
                  ref={inputRef}
                  autoComplete="off"
                  autoCapitalize="off"
                  spellCheck={false}
                  lang="ja"
                  aria-label="Japanese answer"
                  placeholder="Gõ hoặc nói tiếng Nhật…"
                  value={answer}
                  onChange={(event) => setAnswer(event.target.value)}
                  readOnly={dictating} onKeyDown={dictating ? undefined : handleEnter}
                  onCompositionStart={() => setIsComposing(true)}
                  onCompositionEnd={() => setIsComposing(false)}
                  disabled={submitting}
                />
              </div>
            )}
            {!submittedAnswer ? (
              <>
                {!tiles && <><Dictation key={sessionIndex} disabled={submitting || isComposing} onBusy={changeMic}
                  onText={text => {
                    const field = inputRef.current
                    if (!field) return
                    const start = field.selectionStart
                    const end = field.selectionEnd
                    setAnswer(answer.slice(0, start) + text + answer.slice(end))
                    requestAnimationFrame(() => {
                      if (field.isConnected && inputRef.current === field) {
                        field.focus()
                        field.setSelectionRange(start + text.length, start + text.length)
                      }
                    })
                  }} />
                <p id="typing-shortcuts" aria-label="Xuống dòng bằng Shift hoặc Alt cộng Enter">
                  <CornerDownLeft size={15} aria-hidden="true" /> Shift / Alt + Enter
                </p></>}
                <button type="button" className="submit-hint" disabled={submitting || dictating || (tiles && !answer)} onClick={() => void submitAnswer()}>
                  <Check size={17} aria-hidden="true" />
                  {submitting ? 'Đang lưu…' : test ? 'Nộp câu này' : 'Kiểm tra'}
                  {!tiles && <kbd>Enter</kbd>}
                </button>
              </>
            ) : (
              <div className="answer-review">
                <div className="review-result">
                  {blind ? <span style={{ whiteSpace: 'pre-wrap' }}>Đã nộp · {submittedAnswer.typed || 'Để trống'}</span> : (
                    <strong className={submittedAnswer.correct ? 'correct-label' : 'wrong-label'}>
                      {submittedAnswer.correct ? <><Check size={16} /> Chính xác</> : 'Chưa đúng'}
                    </strong>
                  )}
                  {!test && !submittedAnswer.correct && <>
                    <button type="button" onClick={() => { setRetrying(true); setRevealed(false); playAudio() }}>
                      <RotateCcw size={14} /> Thử lại
                    </button>
                    <button type="button" onClick={() => setRevealed(!revealed)}>
                      {revealed ? 'Ẩn đáp án' : 'Xem đáp án'}
                    </button>
                  </>}
                </div>
                {showSolution && <div className="solution">
                  <Subtitle key={activeCard.note_id} answer={submittedAnswer}
                    display={activeCard.display ?? {
                      lines: [[{ text: submittedAnswer.expected, status: '', reading: '' }]], words: [],
                    }} />
                  {activeCard.reading && <p>{activeCard.reading}</p>}
                  {activeCard.meaning && (activeCard.hint?.length || /[①-⑳]/u.test(activeCard.meaning)
                    ? <Hint key={activeCard.note_id} blocks={activeCard.hint} text={activeCard.meaning} />
                    : <p>{activeCard.meaning}</p>)}
                  {activeCard.sentence && activeCard.sentence !== submittedAnswer.expected && <p>{activeCard.sentence}</p>}
                </div>}
                <button ref={nextButtonRef} type="button" className="next-button" onClick={advance}>
                  {allDone ? 'Xem tổng kết' : 'Câu chưa làm tiếp theo'}
                  {!tiles && <kbd>Enter</kbd>}
                </button>
              </div>
            )}
            <div className="step-controls">
              <button disabled={submitting || !sessionIndex} onClick={() => goTo(sessionIndex - 1)}>
                <ArrowLeft size={16} aria-hidden="true" /> Câu trước
              </button>
              <span>{blind ? 'Test' : `${correctCount}/${completedCount} đúng`}</span>
              <button disabled={submitting || sessionIndex === session.cards.length - 1} onClick={() => goTo(sessionIndex + 1)}>
                Câu sau <ArrowRight size={16} aria-hidden="true" />
              </button>
            </div>
          </section>
        )}

        {session && sessionFinished && (
          <section className="welcome-panel finish-panel">
            <span className="eyebrow">SESSION COMPLETE</span>
            <div className="finish-score">{accuracy}<span>%</span></div>
            <h1>Well listened.</h1>
            <p>You got {correctCount} of {session.cards.length} answers right in <strong>{session.deck_name}</strong>.</p>
            <button type="button" className="review-link" onClick={() => goTo(Math.max(0, answers.findIndex(item => !item?.correct)))}>
              Xem lại từng câu
            </button>
            <button type="button" className="primary-button" onClick={() => {
              setSession(null)
              setSessionIndex(0)
              setAnswers([])
              setError('')
            }}>
              <RotateCcw size={16} /> Choose another deck
            </button>
          </section>
        )}
      </section>

      <footer className="page-footer">
        <span>Made for mindful practice</span>
        <span>ANKI · READ-ONLY</span>
      </footer>
    </main>
  )
}

export default App
