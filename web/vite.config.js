import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const backend = 'http://127.0.0.1:8000'

// While developing, Vite serves the page and passes these paths to the Python app.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': backend,
      '/mcp': backend,
      '/healthz': backend,
      '/readyz': backend,
    },
  },
})
