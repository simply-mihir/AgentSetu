import type { Merchant } from './api'

/** What each role in a store is called, and what it allows. */
export const TEAM_ROLES: Record<NonNullable<Merchant['role']>, { label: string; description: string }> = {
  OWNER: { label: 'Owner', description: 'Everything, including the team.' },
  ADMIN: { label: 'Manager', description: 'Products, prices, agent policy, orders and refunds.' },
  OPERATOR: { label: 'Orders only', description: 'See orders and mark them as sent. Cannot change products or decide refunds.' },
}
