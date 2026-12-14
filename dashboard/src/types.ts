export type ClaimStatus =
  "waiting" | "in_progress" | "awaiting_signoff" | "needs_handler" | "decided";

export type DecisionKind = "approve" | "decline" | "refer";

export interface QueueClaim {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  amount_claimed: number;
  submitted_on: string;
  status: ClaimStatus;
  decision: DecisionKind | null;
  payout: number | null;
}

export interface ClaimItem {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Claim {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: ClaimItem[];
  amount_claimed: number;
  documents: ClaimDocument[];
}

export interface Trip {
  destination: string;
  departs_on: string;
  returns_on: string;
  trip_cost: number;
}

export interface Policy {
  policy_id: string;
  customer_id: string;
  plan: string;
  add_ons: string[];
  purchased_on: string;
  sold_through: string;
  trip: Trip;
  travelers: string[];
  status: string;
}

export interface Address {
  street: string;
  city: string;
  state: string;
  zip: string;
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  incident_date: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Customer {
  customer_id: string;
  name: string;
  email: string;
  phone: string;
  date_of_birth: string;
  customer_since: string;
  address: Address;
  previous_claims: PreviousClaim[];
}

export interface Plan {
  plan: string;
  name: string;
  trip_delay_max: number;
  baggage_max: number;
  per_item_limit: number;
  passport_max: number;
  emergency_medical_max: number;
  deductible: number;
}

export interface Decision {
  decision: DecisionKind;
  payout: number;
  reason: string;
  policy_section: string;
  decided_at: string;
}

export interface Payment {
  amount: number;
  paid_at: string;
  signed_off_by: string | null;
  signed_off_by_name: string | null;
  signed_off_at: string | null;
}

export interface Activity {
  at: string;
  note: string;
}

export interface Reading {
  document: string;
  version: string;
  section_id: string;
  title: string;
  read_at: string;
}

export interface ClaimDetail {
  claim_id: string;
  status: ClaimStatus;
  claim: Claim;
  policy: Policy;
  customer: Customer;
  plan: Plan;
  approval_limit: number;
  currency: string;
  decision: Decision | null;
  payment: Payment | null;
  activity: Activity[];
  readings: Reading[];
  attempts: number;
}

export type TodoStatus = "todo" | "in_progress" | "done" | "left_for_handler";

export interface RunTodo {
  claim_id: string;
  title: string;
  position: number;
  status: TodoStatus;
  updated_at: string;
}

export interface Run {
  run_id: number;
  cap: number;
  status: "running" | "finished";
  summary: string | null;
  started_at: string;
  finished_at: string | null;
  todos: RunTodo[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  email: string;
  can_approve_over_limit: boolean;
}

export interface Instructions {
  queue: string;
  claim: string;
}
