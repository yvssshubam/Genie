import { useEffect, useState } from 'react'
import { callServer } from '../api.js'
import AskAddress from '../AskAddress.jsx'
import { Logo } from '../Header.jsx'
import Link from '../Link.jsx'
import Loading from '../Loading.jsx'
import LoadProblem from '../LoadProblem.jsx'
import { goTo } from '../navigation.js'
import OrderDetails from '../OrderDetails.jsx'
import PictureNote from '../PictureNote.jsx'
import Problem from '../Problem.jsx'

// Opening this page approves nothing. Only the button sends the yes.
export default function Approve({ previewId, loadUser, loadCart }) {
  const path = `/api/previews/${encodeURIComponent(previewId)}`
  const [preview, setPreview] = useState(null)
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    callServer('GET', path).then(setPreview).catch(setProblem)
  }, [path])

  async function run(action) {
    setBusy(true)
    setProblem(null)
    try {
      await action()
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  const approve = () =>
    run(async () => {
      const order = await callServer('POST', `${path}/approve`)
      setPreview({ ...preview, order_id: order.order_id }) // now it shows "Order placed"
      loadCart().catch(() => {}) // it is empty now
    })

  const giveAddress = (address) =>
    run(async () => {
      const next = await callServer('POST', `${path}/address`, { address_text: address })
      await loadUser() // a home address is saved in the profile too
      goTo(`/approve/${next.confirmation_id}`)
    })

  if (!preview) return problem ? <LoadProblem problem={problem} /> : <Loading />
  const isPlaced = Boolean(preview.order_id)
  return (
    <main className="approve">
      <Logo />
      <OrderDetails
        preview={preview}
        withPicture
        title={<span role="status">{isPlaced ? 'Order placed' : 'Check your order'}</span>}
      >
        <Problem problem={problem} />
        {isPlaced ? (
          <Placed orderId={preview.order_id} />
        ) : (
          <>
            <NextStep preview={preview} busy={busy} onApprove={approve} onAddress={giveAddress} />
            <Link className="btn-second" to="/cart">
              Back to my cart
            </Link>
          </>
        )}
      </OrderDetails>
      <PictureNote />
    </main>
  )
}

// Also shown after a refresh: the server remembers which order this preview became.
function Placed({ orderId }) {
  return (
    <>
      <Link className="btn" to={`/orders/${orderId}`}>
        Track your order
      </Link>
      <p className="small">You can go back to Claude or Cursor now and say: I approved it.</p>
    </>
  )
}

function NextStep({ preview, busy, onApprove, onAddress }) {
  if (preview.replaced_by) {
    return (
      <p>
        You already gave the address. <Link to={`/approve/${preview.replaced_by}`}>Go on</Link>
      </p>
    )
  }
  if (preview.problem) {
    return <p className="problem">{preview.problem.message} Please preview your cart again.</p>
  }
  if (preview.question) {
    return <AskAddress question={preview.question} city={preview.city} busy={busy} onAddress={onAddress} />
  }
  return (
    <>
      {preview.approval.reasons.map((reason) => (
        <p key={reason.code} className="problem">
          {reason.message}
        </p>
      ))}
      <button type="button" className="btn" disabled={busy} onClick={onApprove}>
        Approve and place order: ₹{preview.total}
      </button>
    </>
  )
}
