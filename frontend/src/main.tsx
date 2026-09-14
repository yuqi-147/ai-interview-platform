/** 功能：React 应用入口，挂载根组件并加载全局样式。 */
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import AppRouter from './AppRouter'
import './index.css'
createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><AppRouter /></BrowserRouter></StrictMode>)
