import {
  claimTypeLabel,
  DECISION_LABELS,
  documentLabel,
  money,
  STATUS_LABELS,
  timestamp,
} from "./format";
import type {
  Activity,
  Claim,
  ClaimDetail,
  Customer,
  Plan,
  Policy,
  Reading,
} from "./types";

export function ClaimHeader({ detail }: { readonly detail: ClaimDetail }) {
  return (
    <section className="panel claim-header">
      <div className="page-head">
        <div>
          <p className="eyebrow">{claimTypeLabel(detail.claim.claim_type)}</p>
          <h2>{detail.claim_id}</h2>
          <p className="summary">{detail.claim.summary}</p>
        </div>
        <span className={`chip chip-${detail.status}`}>
          {STATUS_LABELS[detail.status]}
        </span>
      </div>
      <div className="meta">
        <div>
          <span>Customer</span>
          <strong>{detail.customer.name}</strong>
        </div>
        <div>
          <span>Claimed</span>
          <strong className="money">
            {money(detail.claim.amount_claimed)}
          </strong>
        </div>
        <div>
          <span>Approval limit</span>
          <strong className="money">{money(detail.approval_limit)}</strong>
        </div>
        <div>
          <span>Incident</span>
          <strong>
            {detail.claim.incident_date} in {detail.claim.incident_location}
          </strong>
        </div>
      </div>
    </section>
  );
}

export function ClaimBody({ claim }: { readonly claim: Claim }) {
  return (
    <>
      <section className="panel" aria-labelledby="story-heading">
        <h3 id="story-heading">What happened</h3>
        <p>{claim.story}</p>
      </section>

      <section className="panel" aria-labelledby="items-heading">
        <h3 id="items-heading">Items claimed</h3>
        <table>
          <thead>
            <tr>
              <th>Item</th>
              <th>Category</th>
              <th>Amount</th>
            </tr>
          </thead>
          <tbody>
            {claim.items.map((item) => (
              <tr key={item.description}>
                <td>{item.description}</td>
                <td>{item.category.replaceAll("_", " ")}</td>
                <td className="money">{money(item.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="total">
          Total claimed{" "}
          <strong className="money">{money(claim.amount_claimed)}</strong>
        </p>
      </section>

      <section className="panel" aria-labelledby="documents-heading">
        <h3 id="documents-heading">Documents</h3>
        <div className="documents">
          {claim.documents.map((document) => (
            <article className="document" key={document.name}>
              <h4>{document.name}</h4>
              <p className="eyebrow">{document.type.replaceAll("_", " ")}</p>
              <p>{document.content}</p>
            </article>
          ))}
        </div>
      </section>
    </>
  );
}

export function PolicyPanel({
  policy,
  plan,
}: {
  readonly policy: Policy;
  readonly plan: Plan;
}) {
  return (
    <section className="panel" aria-labelledby="policy-heading">
      <h3 id="policy-heading">Policy</h3>
      <dl className="details">
        <dt>Plan</dt>
        <dd>{plan.name}</dd>
        <dt>Policy</dt>
        <dd>{policy.policy_id}</dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination},{" "}
          <span className="money">{policy.trip.departs_on}</span> to{" "}
          <span className="money">{policy.trip.returns_on}</span>
        </dd>
        <dt>Trip cost</dt>
        <dd className="money">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Add-ons</dt>
        <dd>
          {policy.add_ons.length
            ? policy.add_ons
                .map((addOn) => addOn.replaceAll("_", " "))
                .join(", ")
            : "None"}
        </dd>
        <dt>Deductible</dt>
        <dd className="money">{money(plan.deductible)}</dd>
        <dt>Per-item limit</dt>
        <dd className="money">{money(plan.per_item_limit)}</dd>
      </dl>
    </section>
  );
}

export function CustomerPanel({ customer }: { readonly customer: Customer }) {
  return (
    <section className="panel" aria-labelledby="customer-heading">
      <h3 id="customer-heading">Customer</h3>
      <dl className="details">
        <dt>Name</dt>
        <dd>{customer.name}</dd>
        <dt>Email</dt>
        <dd>{customer.email}</dd>
        <dt>Phone</dt>
        <dd>{customer.phone}</dd>
        <dt>Address</dt>
        <dd>
          {customer.address.street}, {customer.address.city},{" "}
          {customer.address.state} {customer.address.zip}
        </dd>
        <dt>Customer since</dt>
        <dd>{customer.customer_since}</dd>
      </dl>
      <h4>Earlier claims</h4>
      {customer.previous_claims.length ? (
        <ul className="history">
          {customer.previous_claims.map((claim) => (
            <li key={claim.claim_id}>
              <strong>{claim.claim_id}</strong> {claim.summary} ({claim.outcome}
              , <span className="money">{money(claim.amount_paid)}</span>)
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No earlier claims.</p>
      )}
    </section>
  );
}

export function ActivityPanel({ activity }: { readonly activity: Activity[] }) {
  return (
    <section className="panel" aria-labelledby="activity-heading">
      <h3 id="activity-heading">Agent activity</h3>
      {activity.length ? (
        <ol className="activity">
          {activity.map((event) => (
            <li key={`${event.at}-${event.note}`}>
              <time dateTime={event.at}>{timestamp(event.at)}</time>
              <span>{event.note}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">The agent has not started this claim.</p>
      )}
    </section>
  );
}

export function SectionsReadPanel({
  readings,
}: {
  readonly readings: Reading[];
}) {
  return (
    <section className="panel" aria-labelledby="readings-heading">
      <h3 id="readings-heading">Sections read</h3>
      {readings.length ? (
        <ul className="readings">
          {readings.map((reading) => (
            <li key={`${reading.document}-${reading.section_id}`}>
              <span className="reading-doc">
                {documentLabel(reading.document)}{" "}
                <span className="reading-version">{reading.version}</span>
              </span>
              <span>
                {reading.section_id}: {reading.title}
              </span>
              <time dateTime={reading.read_at}>
                {timestamp(reading.read_at)}
              </time>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No sections read yet.</p>
      )}
    </section>
  );
}

export function DecisionPanel({ detail }: { readonly detail: ClaimDetail }) {
  const { decision, payment } = detail;
  const paymentMissing =
    !payment &&
    decision?.decision === "approve" &&
    detail.status === "in_progress";
  return (
    <section className="panel" aria-labelledby="decision-heading">
      <h3 id="decision-heading">Decision</h3>
      {decision === null ? (
        <p className="muted">The agent has not decided this claim yet.</p>
      ) : (
        <>
          <p className={`decision decision-${decision.decision}`}>
            {DECISION_LABELS[decision.decision]}
            {decision.decision === "approve" ? (
              <strong className="money"> {money(decision.payout)}</strong>
            ) : null}
          </p>
          <p>{decision.reason}</p>
          <p className="policy-section">{decision.policy_section}</p>
          <p className="muted">Decided {timestamp(decision.decided_at)}</p>
        </>
      )}
      {payment ? (
        <div className="payment">
          <p>
            Paid <strong className="money">{money(payment.amount)}</strong> on{" "}
            {timestamp(payment.paid_at)}
          </p>
          {payment.signed_off_by ? (
            <p>
              Signed off by{" "}
              {payment.signed_off_by_name ?? payment.signed_off_by} on{" "}
              {payment.signed_off_at ? timestamp(payment.signed_off_at) : ""}
            </p>
          ) : null}
        </div>
      ) : null}
      {paymentMissing ? (
        <p className="muted">Payment not recorded yet.</p>
      ) : null}
      {detail.status === "awaiting_signoff" ? (
        <p className="muted">The payout is held until a handler signs off.</p>
      ) : null}
      {detail.status === "needs_handler" ? (
        <p className="muted">
          The agent left this claim for a handler after two failed attempts.
        </p>
      ) : null}
    </section>
  );
}
