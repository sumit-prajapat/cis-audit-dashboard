import { useSearchParams } from 'react-router-dom'
import { Button, Load, Notice, PageHeader, Section } from '../components/ui'
import { openBillingPortal, startCheckout } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { count, formatDate } from '../lib/format'
import { PLANS } from '../lib/plans'

const SUBSCRIPTION = {
  active: 'Active', trialing: 'Trial', past_due: 'Payment overdue', unpaid: 'Unpaid', canceled: 'Canceled', incomplete: 'Payment not completed',
}

export default function Billing() {
  const { user } = useSession()
  const [params] = useSearchParams()
  const status = useApi('/billing/status')
  const isOwner = user.role === 'owner'
  const go = useAction(async request => { window.location.assign((await request()).url) })
  const checkout = params.get('checkout')

  return (
    <>
      <PageHeader title="Plan and billing" />
      <Load from={status}>
        {data => (
          <div className="space-y-8">
            {checkout === 'success' && <Notice kind="success">Payment received. Your new plan is active as soon as Stripe confirms it, usually within a minute.</Notice>}
            {/^cancell?ed$/.test(checkout) && <Notice kind="info">Checkout was canceled. You have not been charged.</Notice>}
            {data.subscription_status === 'past_due' && <Notice kind="warning">Your last payment failed. Update your payment method to keep your plan.</Notice>}
            <Notice kind="error">{go.error}</Notice>

            <Section title={`You are on the ${data.plan_label} plan`} aside={data.has_billing && SUBSCRIPTION[data.subscription_status]}>
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <p>{data.device_limit === -1 ? `${count(data.device_count, 'device')} in use, no limit` : `${data.device_count} of ${count(data.device_limit, 'device')} in use`}</p>
                  {data.device_limit > 0 && (
                    <div className="mt-2 h-2 w-64 max-w-full overflow-hidden rounded-sm bg-line" aria-hidden>
                      <div className={`h-full ${data.device_count >= data.device_limit ? 'bg-warn-mark' : 'bg-ink'}`} style={{ width: `${Math.min(100, data.device_count / data.device_limit * 100)}%` }} />
                    </div>
                  )}
                  {data.current_period_end && <p className="mt-2 text-sm text-soft">Current period ends {formatDate(data.current_period_end)}</p>}
                </div>
                {data.has_billing && isOwner && <Button variant="quiet" busy={go.busy} onClick={() => go.run(openBillingPortal)}>Payment method and invoices</Button>}
              </div>
            </Section>

            {!data.billing_enabled ? <Notice kind="info">Online payment is not set up on this server, so plans cannot be changed here.</Notice>
              : !isOwner && <Notice kind="info">Only the owner of your organization can change the plan.</Notice>}

            <Section title="Plans">
              <div className="overflow-x-auto"><table className="table">
                <thead><tr><th>Plan</th><th>Price per month</th><th>Devices</th><th>Team members</th><th><span className="sr-only">Action</span></th></tr></thead>
                <tbody>
                  {PLANS.map(plan => (
                    <tr key={plan.id}>
                      <td className="font-semibold">{plan.name}</td>
                      <td className="num">{plan.price ? `$${plan.price}` : 'Free'}</td>
                      <td className="num">{plan.devices}</td>
                      <td>{plan.team ? 'Included' : 'Only you'}</td>
                      <td className="whitespace-nowrap text-right">
                        {plan.id === data.plan ? <span className="font-medium">Your plan</span>
                          : plan.price > 0 && data.billing_enabled && isOwner && <Button variant="quiet" disabled={go.busy} onClick={() => go.run(() => startCheckout(plan.id))}>Choose {plan.name}</Button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            </Section>
            <p className="max-w-prose text-soft">Every plan includes all checks, scan history, compliance mapping, exports, PDF reports and Slack notifications.</p>
          </div>
        )}
      </Load>
    </>
  )
}
