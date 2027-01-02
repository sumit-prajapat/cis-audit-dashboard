/** What each plan really includes. Keep in step with PLANS and PLAN_PRICES in backend/models.py. */
export const PLANS = [
  { id: 'free', name: 'Free', price: 0, devices: 1, team: false },
  { id: 'starter', name: 'Starter', price: 29, devices: 5, team: true },
  { id: 'growth', name: 'Growth', price: 79, devices: 20, team: true },
  { id: 'team', name: 'Team', price: 149, devices: 50, team: true },
]
