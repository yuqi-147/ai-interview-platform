/** 功能：展示可购买套餐，并提供开发环境的下单、模拟支付和订单历史入口。 */
import type { Order, Package } from '../types/api'

interface Props {
  packages: Package[]
  orders: Order[]
  loading: boolean
  onPurchase: (packageCode: string) => Promise<void>
  isAdmin?: boolean
  onOpenAdmin?: () => void
}

const orderStatus = { pending: '待支付', paid: '已支付' }
const money = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' })

function formatTime(value: string | null): string {
  return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—'
}

export function PackagePanel({ packages, orders, loading, onPurchase }: Props) {
  return <>
    <section className="page-intro">
      <div><p className="eyebrow">CREDIT STORE</p><h1>补充你的练习次数</h1><p>选择适合当前准备节奏的套餐。支付完成后，面试次数会立即同步到账户。</p></div>
      <span className="intro-orb">✦</span>
    </section>
    <section>
      <div className="section-heading"><h2>购买面试次数</h2><p>开发环境将创建订单并模拟支付；支付成功后，次数会立即到账。</p></div>
      <div className="package-grid">{packages.map((item) => <article className="package-card" key={item.code}>
        <p className="eyebrow">{item.credits} 次面试</p><h3>{item.name}</h3><p>{item.description}</p><strong>{money.format(item.amount_cents / 100)}</strong>
        <button className="primary-button" disabled={loading} onClick={() => void onPurchase(item.code)}>{loading ? '正在处理…' : '购买并模拟支付'}</button>
      </article>)}</div>
    </section>
    <section>
      <div className="section-heading"><h2>订单历史</h2><p>仅展示当前账户创建的套餐订单。</p></div>
      {orders.length === 0 ? <div className="empty-state">还没有套餐订单。选择上方套餐即可购买面试次数。</div> : <div className="order-list">{orders.map((item) => <article className="order-item" key={item.order_no}>
        <div><strong>{item.package_code}</strong><span>订单号 {item.order_no}</span></div>
        <div><span>{item.credits} 次 · {money.format(item.amount_cents / 100)}</span><span>创建于 {formatTime(item.created_at)}</span></div>
        <div><b className={`status status-${item.status}`}>{orderStatus[item.status]}</b><span>支付于 {formatTime(item.paid_at)}</span></div>
      </article>)}</div>}
    </section>
  </>
}
