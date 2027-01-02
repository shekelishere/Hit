import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  build: { target: 'es2022', assetsInlineLimit: 0, chunkSizeWarningLimit: 900, rollupOptions: { input: { index: 'index.html', stage: 'stage.html' } } },
  server: { proxy: { '/api': 'http://localhost:8787' } },
})
