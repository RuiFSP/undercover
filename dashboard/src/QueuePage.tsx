import { useEffect, useState } from "react";
import { fetchQueue } from "./api";
import {
  claimTypeLabel,
  DECISION_LABELS,
  money,
  STATUS_LABELS,
} from "./format";
import type { ClaimStatus, QueueClaim } from "./types";

const STATUSES: ClaimStatus[] = [
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "decided",
];

export function QueuePage() {
  const [claims, setClaims] = useState<QueueClaim[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await fetchQueue();
        if (active) {
          setClaims(data);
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
