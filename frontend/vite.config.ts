import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 负责人 C:VITE_ 变量构建时注入(与 Next.js 的运行时 NEXT_PUBLIC_ 不同)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/ws': { target: 'ws://localhost:8000', ws: true },
    },
  },
  define: {
    global: 'globalThis', // Leaflet 需要
  },
});
