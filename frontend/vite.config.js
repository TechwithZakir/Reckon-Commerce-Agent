import path from 'path'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import frappeui from 'frappe-ui/vite'

const app = path.resolve(import.meta.dirname, '../rai_commerce_agent')

export default defineConfig(({ command }) => ({
  plugins: [
    frappeui({
      frappeProxy: command === 'serve', // the proxy plugin is for dev only and stalls a build
      lucideIcons: true,
      jinjaBootData: true,
      buildConfig: {
        outDir: path.join(app, 'public/frontend'),
        indexHtmlPath: path.join(app, 'www/ai.html'),
        baseUrl: '/assets/rai_commerce_agent/frontend/',
        emptyOutDir: true,
        sourcemap: false,
      },
    }),
    vue(),
  ],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, 'src') },
    dedupe: ['vue', 'vue-router', 'frappe-ui'],
  },
}))
