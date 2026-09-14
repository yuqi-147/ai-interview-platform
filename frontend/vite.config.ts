/** 功能：配置 React 插件与本地 FastAPI 反向代理。 */
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
export default defineConfig({ plugins: [react()], server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } } } })
