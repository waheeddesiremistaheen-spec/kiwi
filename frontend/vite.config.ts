import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Backend base for the dev-server proxy (override with KH_BACKEND env if needed)
const backend = process.env.KH_BACKEND || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    strictPort: false,
    // this is a personal local app: accept any host header (incl. sandbox previews)
    allowedHosts: true as unknown as string[],
    proxy: {
      '/api': { target: backend, changeOrigin: true },
      '/demo-files': { target: backend, changeOrigin: true },
      '/ws': { target: backend.replace(/^http/, 'ws'), ws: true },
    },
  },
  preview: {
    port: 3000,
    proxy: {
      '/api': { target: backend, changeOrigin: true },
      '/demo-files': { target: backend, changeOrigin: true },
      '/ws': { target: backend.replace(/^http/, 'ws'), ws: true },
    },
  },
  build: { outDir: 'dist', sourcemap: false },
})
