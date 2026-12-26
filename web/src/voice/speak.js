// Text to speech, with the browser's own voices: free, and without a key.
//
// This is the only file that knows how speaking works. To use another service, keep speak() and
// stopSpeaking() as they are, and keep the browser as the backup.
const voices = window.speechSynthesis

export const canSpeak = Boolean(voices && window.SpeechSynthesisUtterance)

// The first language that this device has a voice for. Hinglish is written in English letters, so
// an Indian English voice can read it too.
const LANGUAGES = { english: ['en-IN', 'en-GB', 'en'], hinglish: ['hi-IN', 'en-IN', 'en'] }

let waiting = [] // Chrome forgets a sentence that nothing points to, and then falls silent

// Reads the text aloud, and stops what was read before.
export function speak(text, language) {
  if (!canSpeak) return
  stopSpeaking()
  const languages = LANGUAGES[language] ?? LANGUAGES.english
  const voice = findVoice(languages)
  // Sentence by sentence: Chrome stops in the middle of a long text.
  waiting = text.split(/\n+|(?<=[.?!])\s+/).filter((one) => one.trim()).map((sentence) => {
    const utterance = new SpeechSynthesisUtterance(sentence.trim())
    utterance.lang = voice?.lang.replace('_', '-') ?? languages[0]
    if (voice) utterance.voice = voice
    return utterance
  })
  waiting.forEach((utterance) => voices.speak(utterance))
}

export function stopSpeaking() {
  waiting = []
  if (canSpeak) voices.cancel()
}

function findVoice(languages) {
  const all = voices.getVoices()
  for (const language of languages) {
    // Android writes "en_IN"
    const found = all.find((voice) => voice.lang.replace('_', '-').startsWith(language))
    if (found) return found
  }
  return null
}

// The voice belongs to the browser, so it would go on after the page is gone.
if (canSpeak) window.addEventListener('pagehide', stopSpeaking)
