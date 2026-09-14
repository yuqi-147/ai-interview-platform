/** 功能：仅为管理员展示经营概览和套餐运营管理。 */
import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, createManagedPackage, getAdminDashboard, getManagedPackages, updateManagedPackage } from '../lib/api'
import type { AdminDashboard, Package } from '../types/api'

interface Props { token: string; onBack: () => void }

const money = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' })
function errorMessage(error: unknown): string { return error instanceof ApiError ? error.message : '请求失败，请稍后重试。' }

function PackageRow({ item, disabled, onUpdate }: { item: Package; disabled: boolean; onUpdate: (code: string, amountCents: number, isActive: boolean) => Promise<void> }) {
  const [price, setPrice] = useState(String(item.amount_cents / 100))
  useEffect(() => { setPrice(String(item.amount_cents / 100)) }, [item.amount_cents])
  const amountCents = Math.round(Number(price) * 100)
  return <article className="managed-package"><div><strong>{item.name}</strong><span>{item.code} · {item.credits} 次 · {item.description}</span></div><label>价格（元）<input type="number" min="0.01" step="0.01" value={price} onChange={(event) => setPrice(event.target.value)} /></label><div className="package-row-actions"><span className={`status status-${item.is_active ? 'paid' : 'pending'}`}>{item.is_active ? '已上架' : '已下架'}</span><button className="secondary-button" disabled={disabled || !Number.isFinite(amountCents) || amountCents < 1} onClick={() => void onUpdate(item.code, amountCents, item.is_active)}>保存价格</button><button className="text-button" disabled={disabled} onClick={() => void onUpdate(item.code, item.amount_cents, !item.is_active)}>{item.is_active ? '下架' : '上架'}</button></div></article>
}

export function AdminPage({ token, onBack }: Props) {
  const [dashboard, setDashboard] = useState<AdminDashboard | null>(null)
  const [packages, setPackages] = useState<Package[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [draft, setDraft] = useState({ code: '', name: '', price: '', credits: '5', description: '' })

  async function refresh(): Promise<void> {
    setLoading(true)
    try { const [nextDashboard, nextPackages] = await Promise.all([getAdminDashboard(token), getManagedPackages(token)]); setDashboard(nextDashboard); setPackages(nextPackages); setError(null) }
    catch (caught) { setError(errorMessage(caught)) }
    finally { setLoading(false) }
  }
  useEffect(() => { void refresh() }, [token])
  async function update(code: string, amountCents: number, isActive: boolean): Promise<void> { setLoading(true); try { await updateManagedPackage(token, code, { amount_cents: amountCents, is_active: isActive }); await refresh() } catch (caught) { setError(errorMessage(caught)); setLoading(false) } }
  async function create(event: FormEvent<HTMLFormElement>): Promise<void> { event.preventDefault(); const amountCents = Math.round(Number(draft.price) * 100); if (!Number.isFinite(amountCents) || amountCents < 1) { setError('请输入大于 0 的套餐价格'); return }; setLoading(true); try { await createManagedPackage(token, { code: draft.code.trim(), name: draft.name.trim(), amount_cents: amountCents, credits: Number(draft.credits), description: draft.description.trim() }); setDraft({ code: '', name: '', price: '', credits: '5', description: '' }); await refresh() } catch (caught) { setError(errorMessage(caught)); setLoading(false) } }

  return <main className="workspace admin-layout"><header className="topbar"><div><p className="eyebrow">ADMIN CONSOLE</p><h1>运营管理</h1></div><button className="text-button" onClick={onBack}>← 返回工作台</button></header>{error && <p className="workspace-error">{error}</p>}<section className="admin-metrics"><article><span>注册用户</span><strong>{dashboard?.registered_user_count ?? '—'}</strong></article><article><span>已支付订单</span><strong>{dashboard?.paid_order_count ?? '—'}</strong></article><article><span>累计交易额</span><strong>{dashboard ? money.format(dashboard.paid_order_amount_cents / 100) : '—'}</strong></article></section><section><div className="section-heading"><h2>上架新套餐</h2><p>套餐编码创建后不可修改；历史订单会保留创建时的价格和次数。</p></div><form className="package-form" onSubmit={(event) => void create(event)}><input required placeholder="套餐编码，如 growth_30" value={draft.code} onChange={(event) => setDraft({ ...draft, code: event.target.value })} /><input required placeholder="套餐名称" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} /><input required type="number" min="0.01" step="0.01" placeholder="价格（元）" value={draft.price} onChange={(event) => setDraft({ ...draft, price: event.target.value })} /><input required type="number" min="1" placeholder="面试次数" value={draft.credits} onChange={(event) => setDraft({ ...draft, credits: event.target.value })} /><input required className="package-description" placeholder="套餐说明" value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} /><button className="primary-button" disabled={loading}>创建并上架</button></form></section><section><div className="section-heading"><h2>套餐管理</h2><p>调整价格或上/下架不会影响已创建订单。</p></div><div className="managed-package-list">{packages.map((item) => <PackageRow key={item.code} item={item} disabled={loading} onUpdate={update} />)}</div></section></main>
}
