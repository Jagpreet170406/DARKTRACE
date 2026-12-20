import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig(() => {

  return {
    plugins: [react()],
    server: {
      proxy: {
        '/api': {
          target: 'http://backend:8000',
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ''),
          configure: (proxy) => {
            proxy.on('proxyReq', (proxyReq) => {
              const apiKey = process.env.DARKTRACE_API_KEY

              if (apiKey) {
                proxyReq.setHeader('X-DARKTRACE-API-KEY', apiKey)
              }
            })
          },
        },
      },
    },
  }
})
