// Grey boxes while a page loads. They come after a moment, so a quick answer doesn't make them flash.
export default function Loading() {
  return (
    <div className="wrap" role="status">
      <span className="sr-only">Loading...</span>
      <div className="wait wait-dish" />
      <div className="wait wait-dish" />
      <div className="wait wait-dish" />
    </div>
  )
}
