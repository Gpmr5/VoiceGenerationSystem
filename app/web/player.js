// Shared by the standalone page and AIChatAssistant.
export function createPlayer(audio, url, report) {
  let active
  let clipUrl

  function clear() {
    audio.pause()
    audio.removeAttribute('src')
    audio.load()
    if (clipUrl) URL.revokeObjectURL(clipUrl)
    clipUrl = undefined
  }

  function finish(run, state, message) {
    if (active !== run) return
    active = undefined
    run.controller.abort()
    run.queue.length = 0
    clear()
    report(state, message)
  }

  function play(run) {
    const part = run.part
    report('playing', `Тоглуулж байна · ${part.index}/${part.total}`)
    audio.play().catch(() => {
      if (active === run && run.part === part && !run.paused) {
        run.paused = true
        report('paused', 'Үргэлжлүүлэх товчийг дарна уу.')
      }
    })
  }

  function next(run) {
    if (active !== run || run.paused || run.part) return
    const part = run.queue.shift()
    if (!part) {
      if (run.complete) finish(run, 'done', 'Тоглуулж дууслаа.')
      else report('loading', 'Дараагийн хэсгийг бэлтгэж байна…')
      return
    }
    run.part = part
    clear()
    const bytes = Uint8Array.from(atob(part.wav), char => char.charCodeAt(0))
    clipUrl = URL.createObjectURL(new Blob([bytes], { type: 'audio/wav' }))
    audio.src = clipUrl
    play(run)
  }

  function ended() {
    if (!active?.part || !audio.ended) return
    active.part = null
    next(active)
  }

  function error() {
    if (active?.part && audio.error) finish(active, 'error', 'Аудиог тоглуулж чадсангүй.')
  }

  audio.addEventListener('ended', ended)
  function playing() {
    if (active?.paused && active.part) {
      active.paused = false
      report('playing', `Тоглуулж байна · ${active.part.index}/${active.part.total}`)
    }
  }

  audio.addEventListener('error', error)
  audio.addEventListener('playing', playing)

  async function start(text, voice) {
    stop()
    const run = { controller: new AbortController(), queue: [], complete: false, paused: false }
    active = run
    report('loading', 'Дуу үүсгэж байна…')
    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, voice }),
        signal: run.controller.signal,
      })
      if (!response.ok) {
        const detail = await response.json().catch(() => ({}))
        throw new Error(detail.error ?? 'Дуу үүсгэж чадсангүй.')
      }
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
      let pending = ''
      try {
        while (active === run) {
          const { done, value } = await reader.read()
          if (done || active !== run) break
          pending += value
          const lines = pending.split('\n')
          pending = lines.pop()
          for (const line of lines) {
            const event = JSON.parse(line)
            if (event.type === 'error') throw new Error(event.error)
            if (event.type === 'audio') run.queue.push(event)
            if (event.type === 'done') run.complete = true
            next(run)
          }
        }
        if (active === run && !run.complete) throw new Error('Аудио урсгал тасарлаа.')
      } finally {
        await reader.cancel().catch(() => {})
        reader.releaseLock()
      }
    } catch (error) {
      finish(run, 'error', error.message)
    }
  }

  function stop() {
    if (active) finish(active, 'idle', '')
    else clear()
  }

  return {
    start,
    stop,
    pause() {
      if (!active || active.paused) return
      active.paused = true
      audio.pause()
      report('paused', 'Түр зогсоосон.')
    },
    resume() {
      if (!active?.paused) return
      active.paused = false
      if (active.part) play(active)
      else next(active)
    },
    dispose() {
      stop()
      audio.removeEventListener('ended', ended)
      audio.removeEventListener('error', error)
      audio.removeEventListener('playing', playing)
    },
  }
}
