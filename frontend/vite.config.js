import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// On Vercel the API address comes from .env.production. A VITE_API_URL variable left in the
// project settings would silently win over that file, so it is ignored there.
if (process.env.VERCEL) delete process.env.VITE_API_URL

export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
})
