"use client";
import { api, label, type Billing } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell, useMe } from "@/components/ui";

export default function BillingPage() {
  const { data, error, reload } = useLoad<Billing>("/billing");
  const action = useAction();
  const me = useMe();
  const go = (path: string, body?: object) =>
    action.run(async () => {
      const { url } = await api<{ url: string | null }>(path, "POST", body);
      if (url) location.assign(url);
      else await reload();
    });

  return (
    <Shell>
      <h1>Plan</h1>
      {!data ? <Loading error={error} retry={reload} /> : (
        <>
          {data.mode === "simulated" && <p className="mock"><strong>Simulated billing.</strong> Changing plan takes no payment.</p>}
          {data.mode === "stripe" && <p className="mock"><strong>Test mode.</strong> Use Stripe test cards. No real money moves. A new plan appears once Stripe confirms it.</p>}
          {data.mode === "off" && <p className="muted">Payments are not set up, so the plan cannot be changed here.</p>}
          <Alert>{action.error}</Alert>
          <ul className="ruled">
            {Object.entries(data.plans).map(([name, limits]) => (
              <li key={name} className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <strong>{label(name)}</strong>
                  <p className="muted">{limits.vehicles} vehicles, {limits.inspections_per_month} inspections a month, {limits.members} members</p>
                </div>
                {name === data.plan ? <span className="chip chip--good">Current plan</span>
                  : me?.role === "owner" && data.mode !== "off" && !data.has_subscription
                    && (data.mode === "simulated" || name !== "free") && (
                    <button className="btn" disabled={action.busy} onClick={() => go("/billing/checkout", { plan: name })}>
                      Switch to {label(name)}
                    </button>
                  )}
              </li>
            ))}
          </ul>
          {data.has_subscription && me?.role === "owner" && (
            <button className="btn" disabled={action.busy} onClick={() => go("/billing/portal")}>Manage subscription</button>
          )}
        </>
      )}
    </Shell>
  );
}
