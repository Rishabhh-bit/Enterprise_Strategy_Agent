import process from 'node:process'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const API_TARGET = process.env.API_TARGET || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  // GitHub Pages serves project sites from /<repo>/; the Pages workflow sets VITE_BASE.
  base: process.env.VITE_BASE || '/',
  server: {
    hmr: process.env.PLAYWRIGHT ? false : undefined,
    proxy: {
      '/auth': API_TARGET,
      '/me': API_TARGET,
      '/threads': API_TARGET,
      '/runs': API_TARGET,
      '/files': API_TARGET,
      '/datasets': API_TARGET,
      '/results': API_TARGET,
      '/citations': API_TARGET,
      '/briefs': API_TARGET,
      '/exports': API_TARGET,
      '/watches': API_TARGET,
      '/admin': API_TARGET,
      '/workspace': API_TARGET,
      '/plans': API_TARGET,
      '/billing': API_TARGET,
      '/demo/start': API_TARGET,
      '/messages': API_TARGET,
      '/saved-questions': API_TARGET,
      '/healthz': API_TARGET,
    },
  },
})
