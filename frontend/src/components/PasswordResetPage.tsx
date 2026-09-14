/** 功能：承接邮件中的一次性令牌，完成未登录状态的密码重置。 */
import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { confirmPasswordReset } from '../lib/api'

function errorMessage(error: unknown): string { return error instanceof Error ? error.message : '重置失败，请重新申请。' }

export function PasswordResetPage() {
  const [params] = useSearchParams(); const token = params.get('token') ?? ''
  const [password, setPassword] = useState(''); const [confirmation, setConfirmation] = useState(''); const [loading, setLoading] = useState(false); const [error, setError] = useState<string | null>(token ? null : '重置链接缺少一次性令牌'); const [success, setSuccess] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> { event.preventDefault(); setError(null); if (password !== confirmation) { setError('两次输入的新密码不一致'); return } setLoading(true); try { await confirmPasswordReset(token, password); setSuccess(true) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  return <main className="auth-layout"><section className="brand-panel"><p className="eyebrow">ACCOUNT SECURITY</p><h1>用一次性链接，安全恢复你的账户。</h1><p>重置成功后，所有旧登录状态都会立即失效。</p></section><section className="auth-card"><p className="eyebrow">RESET PASSWORD</p><h2>{success ? '密码已重置' : '设置新的登录密码'}</h2>{success ? <div className="reset-success"><span>✓</span><p>请使用新密码重新登录。</p><Link className="primary-button" to="/login">返回登录</Link></div> : <form onSubmit={(event) => void submit(event)}><label>新密码<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required minLength={8} disabled={!token} /></label><label>确认新密码<input type="password" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} required minLength={8} disabled={!token} /></label>{error && <p className="form-error">{error}</p>}<button className="primary-button" disabled={loading || !token}>{loading ? '正在重置…' : '确认重置密码'}</button></form>}<Link className="text-button reset-back-link" to="/login">← 返回登录</Link></section></main>
}
