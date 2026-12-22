export type Angle = "front" | "back" | "left" | "right";
export const ANGLES: Angle[] = ["front", "back", "left", "right"];
export const DAMAGE_TYPES = ["scratch", "dent", "crack", "broken_glass", "broken_lamp", "tyre_damage", "collision_damage"];
export type Point = [number, number];
export type Verdict = "existing" | "possibly_new" | "uncertain";

export type Finding = {
  id: string; damage_type: string; polygon: Point[]; confidence: number | null;
  source: "model" | "manual"; review_status: "pending" | "accepted" | "corrected"; model_version: string;
};
export type Redaction = { kind: "face" | "plate"; box: [number, number, number, number] };
export type Photo = {
  id: string; angle: Angle; width: number; height: number; captured_at: string; redactions: Redaction[];
  redaction_confirmed_at: string | null; detection_status: "queued" | "done" | "failed";
  detection_error: string | null; mock: boolean; by_hand: boolean; findings: Finding[];
};
export type InspectionSummary = {
  id: string; vehicle_id: string; kind: "pickup" | "return"; pickup_id: string | null;
  status: "draft" | "completed"; created_at: string; completed_at: string | null;
};
export type Inspection = InspectionSummary & { photos: Photo[]; comparison_id: string | null };
export type Vehicle = { id: string; plate: string; make: string; model: string; year: number | null; photo_id: string | null };
export type VehicleDetail = Vehicle & { inspections: InspectionSummary[] };
export type Item = {
  id: string; angle: Angle; pickup_finding_id: string | null; return_finding_id: string | null;
  verdict: Verdict; reason: string; decided_by: string | null;
};
export type Comparison = { id: string; pickup_id: string; return_id: string; items: Item[] };

export class ApiError extends Error {
  constructor(message: string, public status: number, public problems: string[] = []) {
    super(message);
  }
}

export async function api<T>(path: string, method = "GET", body?: object): Promise<T> {
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      body: form ? body : body && JSON.stringify(body),
      headers: body && !form ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    throw new ApiError("Cannot reach the server. Check your connection.", 0);
  }
  if (response.status === 401 && path !== "/auth/login") {
    location.assign("/login");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    const message = typeof detail === "string" ? detail
      : Array.isArray(detail) ? "Check the values you entered."
      : detail?.message ?? "Something went wrong. Try again.";
    throw new ApiError(message, response.status, detail?.problems);
  }
  return (response.status === 204 || response.status === 202 ? undefined : await response.json()) as T;
}

export const label = (value: string) => value.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export const when = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export type Role = "owner" | "manager" | "inspector";
export type Me = { id: string; email: string; role: Role; organisation: string; plan: string };
export type Usage = Record<"vehicles" | "inspections_per_month" | "members", number>;
export type Member = { id: string; email: string; role: Role; password?: string | null };
export type Dispute = {
  id: string; inspection_id: string; finding_id: string | null; reason: string; status: "open" | "resolved";
  resolution: string | null; created_at: string;
};
export type Dashboard = {
  vehicles: number; drafts: number; completed: number; open_disputes: number; usage: Usage; limits: Usage | null;
  recent: (InspectionSummary & { plate: string; make: string; model: string; photo_id: string | null })[];
};
export type AuditEntry = { id: string; created_at: string; email: string | null; action: string; detail: Record<string, unknown> };
export type Billing = {
  mode: "off" | "simulated" | "stripe"; plan: string; plans: Record<string, Usage>; usage: Usage; has_subscription: boolean;
};
