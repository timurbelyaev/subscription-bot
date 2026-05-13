export interface User {
  id: number
  first_name: string
}

export interface Subscription {
  plan: 'monthly' | 'quarterly' | 'yearly'
  status: 'active' | 'grace'
  expiry_date: string
  auto_renew: boolean
}

export interface Plan {
  id: string
  label: string
  price: number
}

export interface MeResponse {
  user: User
  channel: { title: string }
  subscription: Subscription | null
  plans: Plan[]
}

export interface Transaction {
  id: string
  amount: string
  status: 'success' | 'pending' | 'failed' | 'refunded'
  kind: 'initial' | 'recurrent' | 'manual'
  created_at: string
}
