import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 负责人 C:VITE_ 变量构建时注入(与 Next.js 的运行时 NEXT_PUBLIC_ 不同)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      // ws: true 必须开：进度 WebSocket 的路径是 /api/v1/ws/tasks/{id}/progress，
      // 走的就是这条 /api 代理；不开 ws 时本地开发连不上（生产环境由 nginx 升级）。
      '/api': { target: 'http://localhost:8000', changeOrigin: true, ws: true },
    },
  },
  define: {
    global: 'globalThis', // Leaflet 需要
  },
});
