import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// tools/demo.py runs a second copy on other ports.
const api = process.env.API_PORT ?? '8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': `http://127.0.0.1:${api}` },
  },
})
