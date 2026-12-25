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

// While developing, Vite serves the page and passes these paths to the Python app.
export default defineConfig({
  plugins: [react(), menuFiles],
  server: {
    proxy: {
      '/api': backend,
      '/mcp': backend,
      '/healthz': backend,
      '/readyz': backend,
    },
  },
})
