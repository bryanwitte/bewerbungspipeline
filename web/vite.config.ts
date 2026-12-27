import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Die gebaute Oberfläche liegt in cvpipe/static/app und wird vom Python-Server unter /app/ ausgeliefert.
// Im Repo, damit niemand Node braucht, nur wer die Oberfläche ändert.
export default defineConfig({
  base: '/app/',
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
  build: { outDir: '../cvpipe/static/app', emptyOutDir: true, chunkSizeWarningLimit: 900, license: { fileName: 'lizenzen.md' } },
  // changeOrigin aus: Der Server vergleicht Host und Origin (cvpipe/schutz.py), beide müssen localhost:5173 bleiben.
  server: {
    port: 5173,
    proxy: Object.fromEntries(
      ['/api', '/static', '/dateien', '/dokumente', '/vorschau'].map((p) => [p, { target: 'http://127.0.0.1:8765', changeOrigin: false }]),
    ),
  },
})
