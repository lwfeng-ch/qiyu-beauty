import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'QIYU_LOCAL_')
  const port = Number(env.QIYU_LOCAL_API_PORT || '8000')
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid local API port')
  return {
    plugins: [vue()],
    server: {
      proxy: {
        '/api': { target: 'http://127.0.0.1:' + port, rewrite: path => path.replace(/^\/api/, '') },
      },
    },
  }
})
