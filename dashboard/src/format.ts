import type { ClaimStatus, DecisionKind, TodoStatus } from "./types";

export const STATUS_LABELS: Record<ClaimStatus, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  awaiting_signoff: "Waiting for sign-off",
  needs_handler: "Left for handler",
  decided: "Decided",
};

export const TODO_STATUS_LABELS: Record<TodoStatus, string> = {
  todo: "To do",
  in_progress: "In progress",
  done: "Done",
  left_for_handler: "Left for handler",
};

export const DOCUMENT_LABELS: Record<string, string> = {
  policy_wording: "Policy wording",
  claims_manual: "Claims manual",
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

export function documentLabel(document: string): string {
  return DOCUMENT_LABELS[document] ?? document.replaceAll("_", " ");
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
