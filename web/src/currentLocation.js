// Asks the browser where the person is. The browser asks for permission first, so call this only
// after a tap. Gives { lat, lng }, or null when it is refused, too slow or not supported.
export function readCurrentLocation() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve(null)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ lat: coords.latitude, lng: coords.longitude }),
      () => resolve(null),
      { timeout: 10000 },
    )
  })
}
