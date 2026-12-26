import { createPlayer } from './player.js'

const form = document.querySelector('#speech-form')
const text = document.querySelector('#text')
const voice = document.querySelector('#voice')
const generate = document.querySelector('#generate')
const generateWav = document.querySelector('#generate-wav')
const cancel = document.querySelector('#cancel')
const status = document.querySelector('#status')
const container = document.querySelector('#result')
const audio = document.querySelector('#audio')
const download = document.querySelector('#download')
let wavController
let wavUrl

function clearDownload() {
  download.hidden = true
  download.removeAttribute('href')
  if (wavUrl) URL.revokeObjectURL(wavUrl)
  wavUrl = undefined
}

function report(message, busy) {
  generate.disabled = busy
  generateWav.disabled = busy
  cancel.disabled = !busy
  status.textContent = message
  container.hidden = !audio.hasAttribute('src')
}

const player = createPlayer(audio, '/api/speech/stream', (state, message) =>
  report(message, ['loading', 'playing', 'paused'].includes(state)))
async function loadVoices() {
  try {
    const response = await fetch('/api/voices')
    if (!response.ok) throw new Error()
    const voices = await response.json()
    voice.replaceChildren(...voices.map(item => new Option(item.label, item.id)))
    status.textContent = ''
    generate.disabled = false
    generateWav.disabled = false
  } catch {
    status.textContent = 'Хоолойн жагсаалтыг уншиж чадсангүй.'
  }
}


form.addEventListener('submit', async event => {
  event.preventDefault()
  if (generate.disabled) return
  player.stop()
  clearDownload()
  if (event.submitter !== generateWav) {
    void player.start(text.value, voice.value)
    return
  }
  const controller = new AbortController()
  wavController = controller
  report('Дуу үүсгэж байна…', true)
  try {
    const response = await fetch('/api/speech', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: text.value, voice: voice.value }),
      signal: controller.signal,
    })
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}))
      throw new Error(detail.error ?? 'Дуу үүсгэж чадсангүй.')
    }
    const blob = await response.blob()
    if (wavController !== controller) return
    wavUrl = URL.createObjectURL(blob)
    audio.src = wavUrl
    download.href = wavUrl
    download.hidden = false
    report('Дуу бэлэн.', false)
  } catch (error) {
    if (wavController === controller) report(error.message, false)
  } finally {
    if (wavController === controller) wavController = undefined
  }
})

function cancelWork() {
  wavController?.abort()
  wavController = undefined
  player.stop()
  clearDownload()
  report('Тоглуулалтыг цуцаллаа.', false)
}

cancel.addEventListener('click', cancelWork)
window.addEventListener('pagehide', cancelWork)
void loadVoices()
