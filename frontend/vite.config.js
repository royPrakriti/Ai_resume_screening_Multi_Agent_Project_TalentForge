import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Forward every request that starts with /api to the FastAPI backend.
    // The browser only talks to localhost:5173, so no CORS setup is needed in development.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
})
