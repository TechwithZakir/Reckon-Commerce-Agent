import path from 'path'
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import { barrelImports } from 'frappe-ui/vite'

// Tests do not need the build plugins (proxy, boot data, output paths); only the barrel resolver,
// so `import { Button } from 'frappe-ui'` loads one component instead of the whole library.
export default defineConfig({
  plugins: [barrelImports(), vue()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./tests/setup.js'],
    include: ['tests/**/*.test.js'],
  },
})
