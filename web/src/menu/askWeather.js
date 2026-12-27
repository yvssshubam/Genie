import { callServer, within } from '../api.js'

const PATIENCE = 5000 // milliseconds

// An offer, or null: the weather is normal, no dish fits, or the weather service is slow or away.
export const askWeather = () => within(PATIENCE, callServer('GET', '/api/menu/weather')).catch(() => null)
