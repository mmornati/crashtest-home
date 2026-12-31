import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { viteSingleFile } from 'vite-plugin-singlefile'

// One file: served by `crashtest ui`, and copied with its data in it as the report.
export default defineConfig({
  plugins: [react(), viteSingleFile()],
  build: { outDir: '../src/crashtest/ui', emptyOutDir: true, assetsInlineLimit: 1e8 },
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8321', ws: true, changeOrigin: true } } },
})
