import { createHash } from 'node:crypto'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const backend = 'http://127.0.0.1:8000'

// The names of the built files change with each build. index.html must know those of the menu, so
// that the browser asks for them at once, and not only after the first file has run.
const menuFiles = {
  name: 'menu-files',
  transformIndexHtml: {
    order: 'post',
    handler(html, { bundle }) {
      const files = Object.values(bundle ?? {}) // none while developing
      const menu = files.find((file) => file.facadeModuleId?.endsWith('/menu/MenuSide.jsx'))
      const entry = files.find((file) => file.isEntry)
      const names = menu ? [menu.fileName, ...menu.imports.filter((name) => name !== entry.fileName)] : []
      return html.replace('/* menu files */', names.map((name) => `'/${name}'`).join(', '))
    },
  },
}

// What the browser may load on our pages. It is in the page and not in vercel.json, because the
// script in index.html changes with each build, and only a script with this hash may run.
const safetyRules = {
  name: 'safety-rules',
  transformIndexHtml: {
    order: 'post',
    handler(html, { bundle }) {
      if (!bundle) return html // while developing, Vite adds scripts of its own
      const [, script] = html.match(/<script>([\s\S]*?)<\/script>/)
      const hash = createHash('sha256').update(script).digest('base64')
      const rules = [
        "default-src 'self'",
        `script-src 'self' 'sha256-${hash}'`,
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        'font-src https://fonts.gstatic.com',
        "img-src 'self' data:",
        "connect-src 'self'",
        "media-src 'self' blob:", // Genie's voice
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
      ].join('; ')
      const meta = `<meta http-equiv="Content-Security-Policy" content="${rules}" />`
      return html.replace('<meta charset="UTF-8" />', `$&\n    ${meta}`)
    },
  },
}

// While developing, Vite serves the page and passes these paths to the Python app.
export default defineConfig({
  plugins: [react(), menuFiles, safetyRules], // safetyRules is last: it reads the finished script
  server: {
    proxy: {
      '/api': backend,
      '/mcp': backend,
      '/healthz': backend,
      '/readyz': backend,
    },
  },
})
