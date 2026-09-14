/** 功能：提供登录、注册和安全找回密码入口。 */
import { useState, type FormEvent } from 'react'
import { confirmPasswordReset, requestPasswordReset } from '../lib/api'

interface Props { loading: boolean; error: string | null; onLogin: (email: string, password: string) => Promise<void>; onRegister: (email: string, password: string, name: string) => Promise<void> }
type Mode = 'login' | 'register' | 'forgot' | 'reset'

function errorMessage(error: unknown): string { return error instanceof Error ? error.message : '请求失败，请稍后重试。' }

export function LoginPage({ loading, error, onLogin, onRegister }: Props) {
  const [mode, setMode] = useState<Mode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [resetToken, setResetToken] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [localLoading, setLocalLoading] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  function switchMode(next: Mode): void { setMode(next); setPassword(''); setConfirmPassword(''); setLocalError(null); setNotice(null) }
  async function submitAuth(event: FormEvent<HTMLFormElement>): Promise<void> { event.preventDefault(); if (mode === 'register') await onRegister(email, password, name); else await onLogin(email, password) }
  async function requestReset(event: FormEvent<HTMLFormElement>): Promise<void> { event.preventDefault(); setLocalLoading(true); setLocalError(null); try { const result = await requestPasswordReset(email); if (result.debug_reset_token) { setResetToken(result.debug_reset_token); setMode('reset'); setNotice('开发环境已生成一次性重置令牌，请设置新密码。') } else setNotice(result.message) } catch (caught) { setLocalError(errorMessage(caught)) } finally { setLocalLoading(false) } }
  async function resetPassword(event: FormEvent<HTMLFormElement>): Promise<void> { event.preventDefault(); setLocalError(null); if (password !== confirmPassword) { setLocalError('两次输入的新密码不一致'); return } setLocalLoading(true); try { const result = await confirmPasswordReset(resetToken, password); switchMode('login'); setNotice(result.message) } catch (caught) { setLocalError(errorMessage(caught)) } finally { setLocalLoading(false) } }

  const busy = loading || localLoading
  return <main className="auth-layout"><section className="brand-panel"><p className="eyebrow">INTERVIEW COMPASS</p><h1>把每一次模拟面试，变成更接近 Offer 的练习。</h1><p>选择专业面试官，完成多轮作答，获得结构化能力报告。</p><ul><li>预置专业面试官与考察维度</li><li>AI 实时出题与评分</li><li>个人面试历史与成长记录</li></ul></section><section className="auth-card"><p className="eyebrow">WELCOME</p><h2>{mode === 'register' ? '创建你的练习账户' : mode === 'forgot' ? '找回账户密码' : mode === 'reset' ? '设置新的登录密码' : '登录面试罗盘'}</h2>
    {(mode === 'login' || mode === 'register') && <form onSubmit={(event) => void submitAuth(event)}>{mode === 'register' && <label>显示名称<input value={name} onChange={(event) => setName(event.target.value)} required maxLength={60} /></label>}<label>邮箱<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label><label>密码<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required minLength={8} /></label>{(error || localError) && <p className="form-error">{error ?? localError}</p>}{notice && <p className="auth-notice">{notice}</p>}<button className="primary-button" disabled={busy}>{busy ? '处理中…' : mode === 'register' ? '注册并开始练习' : '登录'}</button></form>}
    {mode === 'forgot' && <form onSubmit={(event) => void requestReset(event)}><p className="auth-help">输入注册邮箱。为保护账号，无论邮箱是否存在，系统都会返回相同提示。</p><label>注册邮箱<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>{localError && <p className="form-error">{localError}</p>}{notice && <p className="auth-notice">{notice}</p>}<button className="primary-button" disabled={busy}>{busy ? '正在申请…' : '发送重置链接'}</button></form>}
    {mode === 'reset' && <form onSubmit={(event) => void resetPassword(event)}>{notice && <p className="auth-notice">{notice}</p>}<label>新密码<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required minLength={8} /></label><label>确认新密码<input type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required minLength={8} /></label>{localError && <p className="form-error">{localError}</p>}<button className="primary-button" disabled={busy}>{busy ? '正在重置…' : '确认重置密码'}</button></form>}
    <div className="auth-switches">{mode === 'login' ? <><button className="text-button" onClick={() => switchMode('register')}>没有账户？创建账户</button><button className="text-button" onClick={() => switchMode('forgot')}>忘记密码？</button></> : <button className="text-button" onClick={() => switchMode('login')}>← 返回登录</button>}</div>
  </section></main>
}
