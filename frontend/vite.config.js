import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

// `nenebot dev` sets API_URL; `npm run dev` alone expects the API on its default port.
const api = process.env.API_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  server: {
    // In dev, forward API calls to the FastAPI backend so the app can use
    // relative URLs (/v1/...) in every environment.
    proxy: {
      '/v1': api,
      '/health': api,
    },
  },
})
