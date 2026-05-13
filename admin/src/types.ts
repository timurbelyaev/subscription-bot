export interface StatsResponse {
  active_subscribers: number
  mrr: number
  arr: number
  new_this_month: number
  revenue_this_month: number
  total_revenue: number
  ltv: number
  conversion_rate: number
  churn_rate: number
  growth: { month: string; subscribers: number }[]
  revenue_by_month: { month: string; revenue: number }[]
}

export interface UserSub {
  plan: string
  status: string
  expiry_date: string
  auto_renew: boolean
}

export interface UserRow {
  tg_id: number
  username: string | null
  first_name: string | null
  created_at: string
  subscription: UserSub | null
}

export interface UsersResponse {
  users: UserRow[]
  total: number
}

export interface Transaction {
  id: string
  amount: string
  status: string
  kind: string
  created_at: string
}

export interface SubDetail {
  id: string
  plan: string
  status: string
  started_at: string
  expiry_date: string
  auto_renew: boolean
}

export interface UserCardResponse {
  user: {
    tg_id: number
    username: string | null
    first_name: string | null
    last_name: string | null
    email: string | null
    created_at: string
  }
  subscriptions: SubDetail[]
  transactions: Transaction[]
}

export interface AuditEvent {
  id: number
  actor_id: number | null
  target_user_id: number | null
  action: string
  payload: Record<string, unknown> | null
  created_at: string
}

export interface AuditResponse {
  total: number
  events: AuditEvent[]
}

export interface AdminRow {
  tg_id: number
  role: string
  added_by: number | null
}

export interface AdminsResponse {
  admins: AdminRow[]
  viewer_role: string
}
