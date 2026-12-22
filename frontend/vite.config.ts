import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const { OFFICESTOCK_API_TARGET } = loadEnv(mode, '.', 'OFFICESTOCK_')
  const proxy = { '/api': OFFICESTOCK_API_TARGET || 'http://127.0.0.1:8000' }
  return { plugins: [react()], server: { proxy }, preview: { proxy } }
})
