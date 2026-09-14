/** 功能：提供登录后页面共享的品牌栏、导航与账户操作。 */
import { NavLink, useLocation } from 'react-router'
import type { ReactNode } from 'react'

interface Props { userName: string; credit: number; unlimited: boolean; isAdmin: boolean; onLogout: () => void; children: ReactNode }

export function AppShell({ userName, credit, unlimited, isAdmin, onLogout, children }: Props) {
  const { pathname } = useLocation()

  return <div className="app-frame">
    <header className="app-header">
      <NavLink className="brand" to="/"><span className="brand-mark">◈</span><span>面试罗盘<small>INTERVIEW COMPASS</small></span></NavLink>
      <nav className="main-nav" aria-label="主导航"><NavLink to="/" end>工作台</NavLink><NavLink to="/question-bank/study" className={({ isActive }) => isActive || pathname.startsWith('/question-bank/') ? 'active' : undefined}>题库中心</NavLink><NavLink to="/interviews">我的面试</NavLink><NavLink to="/growth">成长中心</NavLink><NavLink to="/orders">套餐与订单</NavLink>{isAdmin && <NavLink to="/admin">运营管理</NavLink>}</nav>
      <div className="account-actions"><span className={`credit-badge ${unlimited ? 'unlimited-credit' : ''}`}><i>✦</i>{unlimited ? '无限次可用' : `${credit} 次可用`}</span><NavLink className="account-link" to="/account" aria-label="用户中心"><span className="user-chip">{userName.slice(0, 1).toUpperCase()}</span><span>用户中心</span></NavLink><button className="text-button" onClick={onLogout}>退出</button></div>
    </header>{children}
  </div>
}
