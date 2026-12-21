"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { api, label, when, type Inspection, type VehicleDetail } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";
import { Alert, Loading, Shell, canManage, useMe } from "@/components/ui";

export default function VehiclePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data, error, reload } = useLoad<VehicleDetail>(`/vehicles/${id}`);
  const action = useAction();
  const me = useMe();
  const remove = () => action.run(async () => {
    await api(`/vehicles/${id}`, "DELETE");
    router.push("/vehicles");
  });

  const start = (kind: "pickup" | "return", pickup_id: string | null = null) =>
    action.run(async () => {
      const made = await api<Inspection>("/inspections", "POST", { vehicle_id: id, kind, pickup_id });
      router.push(`/inspections/${made.id}/capture`);
    });

  return (
    <Shell back={{ href: "/vehicles", text: "All vehicles" }}>
      {!data ? <Loading error={error} retry={reload} /> : (
        <>
          <div>
            <h1>{data.make} {data.model} {data.year}</h1>
            <p className="plate">{data.plate}</p>
          </div>
          <button className="btn btn--primary" disabled={action.busy} onClick={() => start("pickup")}>
            Start pickup inspection
          </button>
          <Alert>{action.error}</Alert>
          <h2>Inspections</h2>
          {data.inspections.length === 0 ? <p className="muted">None yet. Start with a pickup inspection.</p> : (
            <ul className="ruled">
              {data.inspections.map((i) => (
                <li key={i.id} className="flex flex-wrap items-center justify-between gap-3">
                  <Link href={`/inspections/${i.id}`}>{label(i.kind)}, {when(i.created_at)}</Link>
                  <span className={`chip ${i.status === "completed" ? "chip--good" : "chip--warn"}`}>
                    {i.status === "completed" ? "Completed" : "In progress"}
                  </span>
                  {i.kind === "pickup" && i.status === "completed" && (
                    <button className="btn" disabled={action.busy} onClick={() => start("return", i.id)}>
                      Start return for this pickup
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {canManage(me) && (
            <button className="btn justify-self-start" disabled={action.busy}
                    onClick={() => confirm("Delete this vehicle with all its inspections and photos? This cannot be undone.") && remove()}>
              Delete vehicle
            </button>
          )}
        </>
      )}
    </Shell>
  );
}
