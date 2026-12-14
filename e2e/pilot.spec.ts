import { expect, test } from "@playwright/test";

test.describe.configure({ mode: "serial", timeout: 60000 });

test("the queue shows all twenty-five claims", async ({ page }) => {
  await page.goto("/");
  const table = page.getByRole("table", { name: "Claims queue" });
  await expect(table).toBeVisible();
  await expect(table.getByRole("row")).toHaveCount(26);
  await expect(
    table.getByRole("columnheader", { name: "Decision" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "CLM-1001", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "CLM-1025", exact: true }),
  ).toBeVisible();
});

test("a claim opens in full", async ({ page }) => {
  await page.goto("/#/claims/CLM-1001");
  await expect(page.getByRole("heading", { name: "CLM-1001" })).toBeVisible();
  await expect(page.getByText(/My flight home from Rome/)).toBeVisible();
  await expect(
    page.getByText("Meridian Air cancellation notice"),
  ).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
  await expect(page.getByText("Maya Patel").first()).toBeVisible();
  await expect(page.getByText("$1,000.00")).toBeVisible();
  await expect(
    page.getByText("The agent has not started this claim."),
  ).toBeVisible();
});

test("an activity step appears while the claim is open", async ({
  page,
  request,
}) => {
  await request.post("/api/claims/CLM-1003/start");
  await page.goto("/#/claims/CLM-1003");
  await expect(page.getByText("Agent started the claim.")).toBeVisible();

  await request.post("/api/claims/CLM-1003/activity", {
    data: { note: "Checked the medical bill." },
  });
  await expect(page.getByText("Checked the medical bill.")).toBeVisible({
    timeout: 5000,
  });
});

test("an over-limit payout waits for sign-off and is paid", async ({
  page,
  request,
}) => {
  await request.post("/api/claims/CLM-1007/start");
  const decision = await request.post("/api/claims/CLM-1007/decision", {
    data: {
      decision: "approve",
      payout: 1099,
      reason: "The phone was stolen and the documents support the loss.",
      policy_section: "Section 5: Baggage and Personal Effects",
    },
  });
  expect(decision.ok()).toBeTruthy();

  await page.goto("/#/claims/CLM-1007");
  await expect(
    page.getByRole("heading", { name: "Waiting for sign-off" }),
  ).toBeVisible();
  await page.getByLabel("Handler").selectOption("HND-02");
  await page.getByRole("button", { name: "Sign off and pay" }).click();

  await expect(
    page.getByText("Signed off by Marcus Oyelaran").first(),
  ).toBeVisible();
  await expect(page.getByText("Decided", { exact: true })).toBeVisible();

  await page.goto("/");
  const queueRow = page.getByRole("row").filter({ hasText: "CLM-1007" });
  await expect(queueRow.getByText(/Approved/)).toBeVisible();
});

test("the agent instructions are read only", async ({ page }) => {
  await page.goto("/#/instructions");
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Running the queue" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Working a claim" }),
  ).toBeVisible();
  await expect(
    page.getByText(
      /You are the UnderCover Agent working one travel insurance claim/,
    ),
  ).toBeVisible();
  await expect(page.getByText("Read only")).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
});
