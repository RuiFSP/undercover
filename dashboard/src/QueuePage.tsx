import { useEffect, useState } from "react";
import { fetchCurrentRun, fetchQueue } from "./api";
import {
  claimTypeLabel,
  DECISION_LABELS,
  money,
  STATUS_LABELS,
  TODO_STATUS_LABELS,
} from "./format";
import type { ClaimStatus, QueueClaim, Run } from "./types";

const STATUSES: ClaimStatus[] = [
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "needs_handler",
  "decided",
];

export function QueuePage() {
  const [claims, setClaims] = useState<QueueClaim[] | null>(null);
  const [run, setRun] = useState<Run | null | undefined>(undefined);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [data, current] = await Promise.all([
          fetchQueue(),
          fetchCurrentRun(),
        ]);
        if (active) {
          setClaims(data);
          setRun(current);
          setError("");
        }
      } catch {
        if (active) {
          setError("Could not load the queue.");
        }
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 2000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  if (claims === null) {
    return (
      <p
        className={error ? "error" : "notice"}
        role={error ? "alert" : undefined}
      >
        {error || "Loading the queue."}
      </p>
    );
  }

  return (
    <section aria-labelledby="queue-heading">
      <div className="page-head">
        <div>
          <p className="eyebrow">Claims</p>
          <h2 id="queue-heading">The queue</h2>
        </div>
        {error ? <p className="error">{error}</p> : null}
      </div>

      <section className="panel run-panel" aria-labelledby="run-heading">
        <div className="page-head">
          <div>
            <p className="eyebrow">Current run</p>
            <h3 id="run-heading">To-do list</h3>
          </div>
          {run ? (
            <p className="run-meta">
              Cap {run.cap} claims.{" "}
              {run.status === "running" ? "Running." : "Finished."}
            </p>
          ) : null}
        </div>
        {run === null ? <p className="muted">No run has started.</p> : null}
        {run?.todos.length === 0 ? (
          <p className="muted">No items planned yet.</p>
        ) : null}
        {run?.todos.length ? (
          <ol className="todos">
            {run.todos.map((todo) => (
              <li key={todo.claim_id}>
                <a className="claim-id" href={`#/claims/${todo.claim_id}`}>
                  {todo.claim_id}
                </a>
                <span className="todo-title">{todo.title}</span>
                <span className={`todo-chip todo-chip-${todo.status}`}>
                  {TODO_STATUS_LABELS[todo.status]}
                </span>
              </li>
            ))}
          </ol>
        ) : null}
        {run?.summary ? (
          <p className="run-summary">
            <strong>Summary</strong> {run.summary}
          </p>
        ) : null}
      </section>

      <div className="status-counts">
        {STATUSES.map((status) => (
          <div className="count" key={status}>
            <span>{STATUS_LABELS[status]}</span>
            <strong>
              {claims.filter((claim) => claim.status === status).length}
            </strong>
          </div>
        ))}
      </div>

      <div className="panel table-panel">
        <table aria-label="Claims queue">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Summary</th>
              <th>Claimed</th>
              <th>Status</th>
              <th>Decision</th>
              <th>
                <span className="visually-hidden">Open</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="claim-id" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{claimTypeLabel(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="money">{money(claim.amount_claimed)}</td>
                <td>
                  <span className={`chip chip-${claim.status}`}>
                    {STATUS_LABELS[claim.status]}
                  </span>
                </td>
                <td>
                  {claim.decision ? (
                    <span
                      className={`outcome decision-${claim.decision}`}
                      title={DECISION_LABELS[claim.decision]}
                    >
                      {DECISION_LABELS[claim.decision]}
                      {claim.decision === "approve" && claim.payout !== null ? (
                        <span className="money"> {money(claim.payout)}</span>
                      ) : null}
                    </span>
                  ) : (
                    <span className="muted">None yet</span>
                  )}
                </td>
                <td>
                  <a
                    href={`#/claims/${claim.claim_id}`}
                    aria-label={`Open claim ${claim.claim_id}`}
                  >
                    Open
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
