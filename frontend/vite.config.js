import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// On Vercel the API address comes from .env.production. A VITE_API_URL variable left in the
// project settings would silently win over that file, so it is ignored there.
if (process.env.VERCEL) delete process.env.VITE_API_URL

export default defineConfig(({ mode }) => {
  const api = { target: loadEnv(mode, process.cwd()).VITE_API_URL || 'http://localhost:8000', changeOrigin: true }
  return {
    plugins: [react()],
    // Sign-in goes through the website's own address, like in vercel.json. See src/api/index.js.
    server: { port: 5173, proxy: { '/auth': api, '/orgs': api } },
  }
})
