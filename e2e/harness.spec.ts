import { expect, test } from "@playwright/test";

test.describe.configure({ mode: "serial", timeout: 60000 });

test("the current run's to-do list updates and shows its summary", async ({
  page,
  request,
}) => {
  const runResponse = await request.post("/api/runs", { data: { cap: 3 } });
  expect(runResponse.ok()).toBeTruthy();
  const run = (await runResponse.json()) as { run_id: number };
  const plan = await request.post(`/api/runs/${String(run.run_id)}/todos`, {
    data: {
      items: [
        { claim_id: "CLM-1011", title: "Review CLM-1011: first claim" },
        { claim_id: "CLM-1012", title: "Review CLM-1012: second claim" },
        { claim_id: "CLM-1013", title: "Review CLM-1013: third claim" },
      ],
    },
  });
  expect(plan.ok()).toBeTruthy();

  await page.goto("/");
  const panel = page.getByRole("region", { name: "To-do list" });
  await expect(panel).toBeVisible();
  await expect(panel.getByText("Cap 3 claims. Running.")).toBeVisible();
  await expect(panel.getByText("Review CLM-1011: first claim")).toBeVisible();
  await expect(panel.getByText("To do")).toHaveCount(3);

  const inProgress = await request.post(
    `/api/runs/${String(run.run_id)}/todos/CLM-1011/status`,
    { data: { status: "in_progress" } },
  );
  expect(inProgress.ok()).toBeTruthy();
  await expect(panel.getByText("In progress")).toBeVisible({ timeout: 5000 });

  const done = await request.post(
    `/api/runs/${String(run.run_id)}/todos/CLM-1012/status`,
    { data: { status: "done" } },
  );
  expect(done.ok()).toBeTruthy();
  await expect(panel.getByText("Done")).toBeVisible({ timeout: 5000 });

  const left = await request.post(
    `/api/runs/${String(run.run_id)}/todos/CLM-1013/status`,
    { data: { status: "left_for_handler" } },
  );
  expect(left.ok()).toBeTruthy();
  await expect(panel.getByText("Left for handler")).toBeVisible({
    timeout: 5000,
  });

  const finished = await request.post(
    `/api/runs/${String(run.run_id)}/finish`,
    {
      data: {
        summary: "Worked 3 claims: 1 approved, 1 declined, 1 left for handler.",
      },
    },
  );
  expect(finished.ok()).toBeTruthy();
  await expect(
    panel.getByText(
      "Worked 3 claims: 1 approved, 1 declined, 1 left for handler.",
    ),
  ).toBeVisible({ timeout: 5000 });
  await expect(panel.getByText("Cap 3 claims. Finished.")).toBeVisible();
});

test("a claim shows sections read and the left-for-handler state", async ({
  page,
  request,
}) => {
  const runResponse = await request.post("/api/runs", { data: { cap: 1 } });
  expect(runResponse.ok()).toBeTruthy();
  const run = (await runResponse.json()) as { run_id: number };
  const plan = await request.post(`/api/runs/${String(run.run_id)}/todos`, {
    data: {
      items: [{ claim_id: "CLM-1014", title: "Review CLM-1014: baggage" }],
    },
  });
  expect(plan.ok()).toBeTruthy();

  expect((await request.post("/api/claims/CLM-1014/start")).ok()).toBeTruthy();
  const reading = await request.post("/api/claims/CLM-1014/readings", {
    data: { document: "policy_wording", section_id: "3" },
  });
  expect(reading.ok()).toBeTruthy();
  const firstFailure = await request.post("/api/claims/CLM-1014/failure", {
    data: { note: "provider timeout" },
  });
  expect(firstFailure.ok()).toBeTruthy();
  expect((await request.post("/api/claims/CLM-1014/start")).ok()).toBeTruthy();
  const secondFailure = await request.post("/api/claims/CLM-1014/failure", {
    data: { note: "provider timeout" },
  });
  expect(secondFailure.ok()).toBeTruthy();
  const left = await request.post(
    `/api/runs/${String(run.run_id)}/todos/CLM-1014/status`,
    { data: { status: "left_for_handler" } },
  );
  expect(left.ok()).toBeTruthy();

  await page.goto("/#/claims/CLM-1014");
  const readings = page.getByRole("region", { name: "Sections read" });
  await expect(readings).toBeVisible();
  await expect(readings.getByText(/Policy wording/)).toBeVisible();
  await expect(readings.getByText("3: Trip Delay")).toBeVisible();
  await expect(
    page.getByText("Read Policy wording section 3: Trip Delay."),
  ).toBeVisible();
  await expect(
    page.getByText(
      "The agent left this claim for a handler after two failed attempts.",
    ),
  ).toBeVisible();
  await expect(page.getByText("Left for handler").first()).toBeVisible();
  await expect(
    page.getByText(/Attempt 2 failed: provider timeout/),
  ).toBeVisible();

  await page.goto("/");
  const row = page.getByRole("row").filter({ hasText: "CLM-1014" });
  await expect(row.getByText("Left for handler")).toBeVisible();
});

test("the instructions page shows both instruction sets", async ({ page }) => {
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
    page
      .getByRole("region", { name: "Running the queue" })
      .getByText(/Choose the order from the claim summaries/),
  ).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "Working a claim" })
      .getByText(
        /You are the UnderCover Agent working one travel insurance claim/,
      ),
  ).toBeVisible();
  await expect(page.getByText("Read only")).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
});
