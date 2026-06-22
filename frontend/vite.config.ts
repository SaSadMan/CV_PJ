import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Конфигурация Vite: бэкенд доступен на порту 8000 (localhost)
// Проксируем /api запросы на FastAPI, чтобы избежать CORS в разработке
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
