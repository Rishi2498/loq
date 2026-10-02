import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Address of the LoqAI backend for the dev-server proxy.
// Matches the default FASTAPI_PORT in backend/.env and
// backend/config/settings.py. The launcher exports
// VITE_BACKEND_URL when it starts the backend on another port, so
// honour it here too and the proxy follows automatically.
const backendTarget =
  process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    // Fail loudly instead of silently moving to 5174, which would
    // break any bookmarked/proxied URL.
    strictPort: true,
    proxy: {
      '/api': {
        target: backendTarget,
        changeOrigin: true,
      },
      '/voice': {
        target: backendTarget,
        changeOrigin: true,
      },
      '/health': {
        target: backendTarget,
        changeOrigin: true,
      },
    },
  },
})
