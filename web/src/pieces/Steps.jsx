import { useState } from 'react'
import { stepsLabel } from '../chat/pageFromChat.js'

// What Twiggy did for an answer, as short lines from our server: "Searched the menus: found 3 dishes
// for you". The newest one is at the bottom. A line can also say what didn't work, so no line gets a
// check mark. isWorking: they are arriving now, and the last one may still be running.
export function StepList({ steps, isWorking }) {
  return (
    <ol className={isWorking ? 'steps-list is-working' : 'steps-list'} aria-label="What I did" aria-live={isWorking ? 'polite' : undefined}>
      {steps.map((line, index) => (
        <li key={index}>{line}</li>
      ))}
    </ol>
  )
}

// The one small line that they are folded into
export function StepsButton({ steps, isOpen, onClick }) {
  return (
    <button type="button" className="steps-button" aria-expanded={isOpen} onClick={onClick}>
      {isOpen ? 'Hide the steps' : stepsLabel(steps)}
    </button>
  )
}

// Both together, for "Our chat so far"
export function FoldedSteps({ steps }) {
  const [isOpen, setIsOpen] = useState(false)
  return (
    <>
      <StepsButton steps={steps} isOpen={isOpen} onClick={() => setIsOpen(!isOpen)} />
      {isOpen && <StepList steps={steps} />}
    </>
  )
}
