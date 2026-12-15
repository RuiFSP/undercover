import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import {
  awaitingDetail,
  baseDetail,
  decidedDetail,
  handlers,
  json,
  needsHandlerDetail,
  notFound,
  queueClaims,
  requestUrl,
  runningRun,
  signedOffDetail,
  stubFetch,
} from "./testData";
import type { Instructions, Run } from "./types";

beforeEach(() => {
  window.location.hash = "";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("shows the queue with every status and no run", async () => {
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims") {
      return Promise.resolve(json(queueClaims));
    }
    if (url === "/api/runs/current") {
      return Promise.resolve(notFound());
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  const table = await screen.findByRole("table", { name: "Claims queue" });
  expect(within(table).getByText("CLM-1001")).toBeDefined();
  expect(within(table).getByText("Maya Patel")).toBeDefined();
  expect(within(table).getByText("Waiting")).toBeDefined();
  expect(within(table).getByText("In progress")).toBeDefined();
  expect(within(table).getByText("Waiting for sign-off")).toBeDefined();
  expect(within(table).getByText("Left for handler")).toBeDefined();
  expect(within(table).getAllByText("Decided")).toHaveLength(2);
  expect(within(table).getAllByText("None yet")).toHaveLength(3);
  expect(within(table).getByTitle("Approved").textContent).toContain(
    "$1,150.00",
  );
  expect(within(table).getByTitle("Declined")).toBeDefined();
  expect(within(table).getByTitle("Referred")).toBeDefined();
  expect(screen.getByText("No run has started.")).toBeDefined();
});

it("shows the current run to-do list", async () => {
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims") {
      return Promise.resolve(json(queueClaims));
    }
    if (url === "/api/runs/current") {
      return Promise.resolve(json(runningRun));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  expect(
    await screen.findByRole("heading", { name: "To-do list" }),
  ).toBeDefined();
  expect(screen.getByText("Cap 5 claims. Running.")).toBeDefined();
  expect(screen.getByText("Review CLM-1001: delayed flight")).toBeDefined();
  expect(screen.getByText("To do")).toBeDefined();
  expect(screen.getAllByText("In progress").length).toBeGreaterThan(0);
  expect(screen.getByText("Done")).toBeDefined();
  expect(screen.getAllByText("Left for handler").length).toBeGreaterThan(0);
});

it("puts the claim status counts above the current run", async () => {
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims") {
      return Promise.resolve(json(queueClaims));
    }
    if (url === "/api/runs/current") {
      return Promise.resolve(json(runningRun));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  const counts = await screen.findByRole("group", {
    name: "Claim status counts",
  });
  const run = screen.getByRole("region", { name: "To-do list" });
  expect(counts.nextElementSibling).toBe(run);
});

it("shows a finished run summary", async () => {
  const finishedRun: Run = {
    ...runningRun,
    status: "finished",
    summary:
      "Worked 4 claims: 2 approved, 1 declined, 0 referred, 1 left for handler.",
    finished_at: "2026-06-25T10:00:00+00:00",
  };
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims") {
      return Promise.resolve(json(queueClaims));
    }
    if (url === "/api/runs/current") {
      return Promise.resolve(json(finishedRun));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  expect(await screen.findByText(/Worked 4 claims: 2 approved/)).toBeDefined();
  expect(screen.getByText("Cap 5 claims. Finished.")).toBeDefined();
});

it("shows an empty to-do list before the agent plans", async () => {
  const emptyRun: Run = { ...runningRun, todos: [] };
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims") {
      return Promise.resolve(json(queueClaims));
    }
    if (url === "/api/runs/current") {
      return Promise.resolve(json(emptyRun));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  expect(await screen.findByText("No items planned yet.")).toBeDefined();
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
  expect(screen.getByRole("heading", { name: "Sections read" })).toBeDefined();
  expect(screen.getByText("7: Interpretation notes")).toBeDefined();
  expect(
    screen.getByText("Read Claims manual section 7: Interpretation notes."),
  ).toBeDefined();
});

it("shows a claim left for a handler", async () => {
  window.location.hash = "#/claims/CLM-1006";
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims/CLM-1006") {
      return Promise.resolve(json(needsHandlerDetail));
    }
    if (url === "/api/handlers") {
      return Promise.resolve(json(handlers));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  expect(await screen.findByText("Left for handler")).toBeDefined();
  expect(
    screen.getByText(
      "The agent left this claim for a handler after two failed attempts.",
    ),
  ).toBeDefined();
  expect(
    screen.getByText("Attempt 2 failed: provider timeout Left for a handler."),
  ).toBeDefined();
});

it("shows no sections read for an untouched claim", async () => {
  window.location.hash = "#/claims/CLM-1001";
  stubFetch((input) => {
    const url = requestUrl(input);
    if (url === "/api/claims/CLM-1001") {
      return Promise.resolve(json(baseDetail));
    }
    if (url === "/api/handlers") {
      return Promise.resolve(json(handlers));
    }
    throw new Error(`Unexpected request: ${url}`);
  });

  render(<App />);
  expect(await screen.findByText("No sections read yet.")).toBeDefined();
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

it("shows both instruction sets read only", async () => {
  window.location.hash = "#/instructions";
  const response: Instructions = {
    queue: "# Running the queue\n\nChoose the order of waiting claims.",
    claim: "# Working a claim\n\nYou are the UnderCover Agent.",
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
  expect(
    screen.getByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.getByText(/Choose the order of waiting claims/)).toBeDefined();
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
