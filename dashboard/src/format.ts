import type { ClaimStatus, DecisionKind } from "./types";

export const STATUS_LABELS: Record<ClaimStatus, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  awaiting_signoff: "Waiting for sign-off",
  decided: "Decided",
};

export const CLAIM_TYPE_LABELS: Record<string, string> = {
  trip_delay: "Trip delay",
  trip_cancellation: "Trip cancellation",
  trip_interruption: "Trip interruption",
  baggage: "Baggage",
  baggage_delay: "Baggage delay",
  emergency_medical: "Emergency medical",
  passport: "Passport and documents",
};

export const DECISION_LABELS: Record<DecisionKind, string> = {
  approve: "Approved",
  decline: "Declined",
  refer: "Referred",
};

export function claimTypeLabel(claimType: string): string {
  return CLAIM_TYPE_LABELS[claimType] ?? claimType.replaceAll("_", " ");
}

export function money(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(amount);
}

export function timestamp(value: string): string {
  return new Date(value).toLocaleString("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
