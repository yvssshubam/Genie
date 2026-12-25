import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import AskAddress from '../AskAddress.jsx'
import OrderDetails from '../OrderDetails.jsx'
import Problem from '../Problem.jsx'

// Exactly what would be ordered, with the full address. It comes from our server, not from the AI.
export default function PreviewCard({ saved, busy, onConfirm, onAddress }) {
  const [preview, setPreview] = useState(null)
  const [problem, setProblem] = useState(null)

  // Loaded again after each answer or tap, because the cart may have changed.
  useEffect(() => {
    if (busy) return
    callServer('GET', `/api/previews/${saved.preview_id}`).then(setPreview).catch(setProblem)
  }, [saved.preview_id, busy])

  if (problem) return <Problem problem={problem} />
  if (!preview) return <p className="step">Loading your order...</p>
  // An old order in the chat stays small. Only the one that waits for a yes has the big picture.
  const isOpen = !preview.order_id && !preview.problem
  return (
    <OrderDetails preview={preview} withPicture={isOpen}>
      <NextStep
        preview={preview}
        asksAgain={saved.asks_again}
        busy={busy}
        onConfirm={onConfirm}
        onAddress={onAddress}
      />
    </OrderDetails>
  )
}

function NextStep({ preview, asksAgain, busy, onConfirm, onAddress }) {
  if (preview.order_id) return <p className="small">This order was placed.</p>
  if (preview.problem) return <p className="small">Not valid any more. {preview.problem.message}</p>
  // Genie has just asked the question in the chat, so here is only the box.
  if (preview.question) {
    return <AskAddress city={preview.city} busy={busy} onAddress={onAddress} />
  }
  return (
    <button type="button" className="btn" disabled={busy} onClick={onConfirm}>
      {asksAgain ? 'Yes, place it for exactly' : 'Confirm order:'} ₹{preview.total}
    </button>
  )
}
