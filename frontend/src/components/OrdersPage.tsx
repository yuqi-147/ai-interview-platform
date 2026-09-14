/** 功能：以独立页面承载套餐购买和个人订单历史。 */
import { PackagePanel } from './PackagePanel'
import type { Order, Package } from '../types/api'
interface Props { packages: Package[]; orders: Order[]; loading: boolean; onPurchase: (packageCode: string) => Promise<void> }
export function OrdersPage(props: Props) { return <main className="workspace page-content"><PackagePanel {...props} /></main> }
