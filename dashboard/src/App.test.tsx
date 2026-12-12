import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { ClaimDetail, Handler, Instructions, QueueClaim } from "./types";

const queueClaims: QueueClaim[] = [
  {
    claim_id: "CLM-1001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled by the airline",
    amount_claimed: 420,
    submitted_on: "2026-06-24",
    status: "waiting",
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1002",
    customer_name: "Tom Becker",
    claim_type: "baggage",
    summary: "Suitcase lost on a connecting flight",
    amount_claimed: 1150,
    submitted_on: "2026-07-20",
    status: "in_progress",
    decision: null,
    payout: null,
  },
  {
    claim_id: "CLM-1003",
    customer_name: "Aiko Tanaka",
    claim_type: "emergency_medical",
    summary: "Hospital visit abroad after a fall",
    amount_claimed: 3800,
    submitted_on: "2026-07-02",
    status: "awaiting_signoff",
    decision: "approve",
    payout: 1150,
  },
  {
    claim_id: "CLM-1004",
    customer_name: "Danielle Okafor",
    claim_type: "baggage_delay",
    summary: "Checked bag arrived 31 hours late",
    amount_claimed: 186,
    submitted_on: "2026-07-08",
    status: "decided",
    decision: "decline",
    payout: 0,
  },
  {
    claim_id: "CLM-1005",
    customer_name: "Oliver Grant",
    claim_type: "passport",
    summary: "Passport eaten by a giraffe at breakfast",
    amount_claimed: 243,
    submitted_on: "2026-07-11",
    status: "decided",
    decision: "refer",
    payout: 0,
  },
];

const handlers: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    email: "dana.whitfield@undercover.example",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-02",
    name: "Marcus Oyelaran",
    role: "Claims Handler",
    email: "marcus.oyelaran@undercover.example",
    can_approve_over_limit: true,
  },
];

const baseDetail: ClaimDetail = {
  claim_id: "CLM-1001",
  status: "waiting",
  claim: {
    claim_id: "CLM-1001",
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    incident_date: "2026-06-18",
    incident_location: "Rome, Italy",
    summary: "Flight home canceled by the airline",
    story: "My flight home from Rome was canceled because of a crew problem.",
    items: [
      {
        description: "Airport hotel, one night",
        category: "accommodation",
        amount: 245,
      },
      { description: "Dinner and breakfast", category: "meals", amount: 95 },
      {
        description: "Taxis to the airport",
        category: "transport",
        amount: 80,
      },
    ],
    amount_claimed: 420,
    documents: [
      {
        name: "Meridian Air cancellation notice",
        type: "carrier_report",
        content: "The flight was canceled because of crew availability.",
      },
    ],
  },
  policy: {
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    plan: "premium",
    add_ons: [],
    purchased_on: "2026-04-22",
    sold_through: "Meridian Air checkout",
    trip: {
      destination: "Rome, Italy",
      departs_on: "2026-06-10",
      returns_on: "2026-06-18",
      trip_cost: 3100,
    },
    travelers: ["Maya Patel"],
    status: "active",
  },
  customer: {
    customer_id: "CUS-3001",
    name: "Maya Patel",
    email: "maya.patel@example.com",
    phone: "+1 201 555 0143",
    date_of_birth: "1988-03-14",
    customer_since: "2023-04-11",
    address: {
      street: "48 Wayne Street, Apt 5C",
      city: "Jersey City",
      state: "NJ",
      zip: "07302",
    },
    previous_claims: [
      {
        claim_id: "CLM-0412",
        filed_on: "2024-08-19",
        incident_date: "2024-08-09",
        claim_type: "baggage_delay",
        summary: "Checked bag arrived 30 hours late in Lisbon",
        outcome: "approved",
        amount_paid: 140,
      },
    ],
  },
  plan: {
    plan: "premium",
    name: "UnderCover Premium",
    trip_delay_max: 800,
    baggage_max: 1500,
    per_item_limit: 300,
    passport_max: 250,
    emergency_medical_max: 100000,
    deductible: 50,
  },
  approval_limit: 1000,
  currency: "USD",
  decision: null,
  payment: null,
  activity: [],
};

const decidedDetail: ClaimDetail = {
  ...baseDetail,
  status: "decided",
  decision: {
    decision: "approve",
    payout: 420,
    reason: "The delay was covered. The receipts support the costs.",
    policy_section: "Section 3: Trip Delay",
    decided_at: "2026-06-25T10:00:00+00:00",
  },
  payment: {
    amount: 420,
    paid_at: "2026-06-25T10:00:02+00:00",
    signed_off_by: null,
    signed_off_by_name: null,
    signed_off_at: null,
  },
  activity: [
    {
      at: "2026-06-25T09:59:00+00:00",
      note: "Checked the delay against the policy.",
    },
  ],
};

const awaitingDetail: ClaimDetail = {
  ...baseDetail,
  claim_id: "CLM-1002",
  status: "awaiting_signoff",
  decision: {
    decision: "approve",
    payout: 1150,
    reason: "The suitcase was lost and the items are covered.",
    policy_section: "Section 5: Baggage and Personal Effects",
    decided_at: "2026-06-25T10:00:00+00:00",
  },
  activity: [
    {
      at: "2026-06-25T09:59:00+00:00",
      note: "The payout is held for sign-off.",
    },
  ],
};

const signedOffDetail: ClaimDetail = {
  ...awaitingDetail,
  status: "decided",
  payment: {
    amount: 1150,
    paid_at: "2026-06-25T10:02:00+00:00",
    signed_off_by: "HND-02",
    signed_off_by_name: "Marcus Oyelaran",
    signed_off_at: "2026-06-25T10:02:00+00:00",
  },
};

function json(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") {
    return input;
  }
  if (input instanceof URL) {
    return input.pathname;
  }
  return input.url;
}

function stubFetch(
  handler: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>,
) {
  vi.stubGlobal("fetch", vi.fn(handler));
}

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("shows the queue with every status", async () => {
  stubFetch((input) => {
    if (requestUrl(input) === "/api/claims") {
      return Promise.resolve(json(queueClaims));
    }
    throw new Error(`Unexpected request: ${requestUrl(input)}`);
  });

  render(<App />);
  const table = await screen.findByRole("table", { name: "Claims queue" });
  expect(within(table).getByText("CLM-1001")).toBeDefined();
  expect(within(table).getByText("Maya Patel")).toBeDefined();
  expect(within(table).getByText("Waiting")).toBeDefined();
  expect(within(table).getByText("In progress")).toBeDefined();
  expect(within(table).getByText("Waiting for sign-off")).toBeDefined();
  expect(within(table).getAllByText("Decided")).toHaveLength(2);
  expect(within(table).getAllByText("None yet")).toHaveLength(2);
  expect(within(table).getByTitle("Approved").textContent).toContain(
    "$1,150.00",
  );
  expect(within(table).getByTitle("Declined")).toBeDefined();
  expect(within(table).getByTitle("Referred")).toBeDefined();
});

it("shows a queue error", async () => {
  stubFetch(() => {
    throw new Error("offline");
  });

  render(<App />);
  expect(await screen.findByText("Could not load the queue.")).toBeDefined();
});

it("shows a claim in full", async () => {
  window.location.hash = "#/claims/CLM-1001";
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims/CLM-1001") {
      return Promise.resolve(json(decidedDetail));
    }
    if (url === "/api/handlers") {
      return Promise.resolve(json(handlers));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  expect(
    await screen.findByText(
      "My flight home from Rome was canceled because of a crew problem.",
    ),
  ).toBeDefined();
  expect(screen.getByText("Meridian Air cancellation notice")).toBeDefined();
  expect(screen.getByText("Section 3: Trip Delay")).toBeDefined();
  expect(
    screen.getByText("Checked the delay against the policy."),
  ).toBeDefined();
  expect(screen.getByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("POL-2001")).toBeDefined();
});

it("shows a claim error", async () => {
  window.location.hash = "#/claims/CLM-1001";
  stubFetch(() => {
    throw new Error("offline");
  });

  render(<App />);
  expect(await screen.findByText("Could not load the claim.")).toBeDefined();
});

it("signs off an over-limit payout", async () => {
  window.location.hash = "#/claims/CLM-1002";
  let signedOff = false;
  let postedBody = "";
  stubFetch((input, init) => {
    const url = requestUrl(input);
    if (url === "/api/claims/CLM-1002") {
      return Promise.resolve(
        json(signedOff ? signedOffDetail : awaitingDetail),
      );
    }
    if (url === "/api/handlers") {
      return Promise.resolve(json(handlers));
    }
    if (url === "/api/claims/CLM-1002/sign-off" && init?.method === "POST") {
      signedOff = true;
      if (typeof init.body === "string") {
        postedBody = init.body;
      }
      return Promise.resolve(json(signedOffDetail));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Waiting for sign-off" }),
  ).toBeDefined();
  const select = screen.getByLabelText("Handler");
  fireEvent.change(select, { target: { value: "HND-02" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));

  expect(await screen.findByText("Decided")).toBeDefined();
  expect(postedBody).toBe(JSON.stringify({ handler_id: "HND-02" }));
  expect(
    await screen.findByText(/Signed off by Marcus Oyelaran/),
  ).toBeDefined();
});

it("shows the instructions read only", async () => {
  window.location.hash = "#/instructions";
  const response: Instructions = {
    instructions:
      "# UnderCover Agent instructions\n\nYou are the UnderCover Agent.",
  };
  stubFetch((input) => {
    if (requestUrl(input) === "/api/instructions") {
      return Promise.resolve(json(response));
    }
    throw new Error(`Unexpected request: ${requestUrl(input)}`);
  });

  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "Agent instructions" }),
  ).toBeDefined();
  expect(screen.getByText(/You are the UnderCover Agent/)).toBeDefined();
  expect(screen.getByText("Read only")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows an instructions error", async () => {
  window.location.hash = "#/instructions";
  stubFetch(() => {
    throw new Error("offline");
  });

  render(<App />);
  expect(
    await screen.findByText("Could not load the instructions."),
  ).toBeDefined();
});
