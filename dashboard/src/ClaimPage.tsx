import type { SyntheticEvent } from "react";
import { useEffect, useState } from "react";
import { fetchClaim, fetchHandlers, signOff } from "./api";
import {
  ActivityPanel,
  ClaimBody,
  ClaimHeader,
  CustomerPanel,
  DecisionPanel,
  PolicyPanel,
  SectionsReadPanel,
} from "./ClaimPanels";
import { money } from "./format";
import type { ClaimDetail, Handler } from "./types";

export function ClaimPage({ claimId }: { readonly claimId: string }) {
  const [detail, setDetail] = useState<ClaimDetail | null>(null);
  const [handlers, setHandlers] = useState<Handler[]>([]);
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState("");
  const [signOffError, setSignOffError] = useState("");
  const [signingOff, setSigningOff] = useState(false);

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const [claim, people] = await Promise.all([
          fetchClaim(claimId),
          fetchHandlers(),
        ]);
        if (active) {
          setDetail(claim);
          setHandlers(people);
          setHandlerId((current) => current || people[0]?.handler_id || "");
          setError("");
        }
      } catch {
        if (active) {
          setError("Could not load the claim.");
        }
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 2000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [claimId]);

  const handleSignOff = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSigningOff(true);
    try {
      const updated = await signOff(claimId, handlerId);
      setDetail(updated);
      setSignOffError("");
    } catch {
      setSignOffError("Could not sign off the payment.");
    } finally {
      setSigningOff(false);
    }
  };

  if (detail === null) {
    return (
      <section>
        <p>
          <a href="#/">Back to the queue</a>
        </p>
        <p
          className={error ? "error" : "notice"}
          role={error ? "alert" : undefined}
        >
          {error || "Loading the claim."}
        </p>
      </section>
    );
  }

  return (
    <section>
      <p className="back">
        <a href="#/">Back to the queue</a>
      </p>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      <ClaimHeader detail={detail} />
      <div className="claim-grid">
        <div className="stack">
          <ClaimBody claim={detail.claim} />
          <SectionsReadPanel readings={detail.readings} />
          <ActivityPanel activity={detail.activity} />
        </div>
        <aside className="stack">
          <PolicyPanel policy={detail.policy} plan={detail.plan} />
          <CustomerPanel customer={detail.customer} />
          <DecisionPanel detail={detail} />
          {detail.status === "awaiting_signoff" ? (
            <form
              className="panel signoff"
              onSubmit={(event) => {
                void handleSignOff(event);
              }}
            >
              <h3>Waiting for sign-off</h3>
              <p>
                The approved payout of{" "}
                <strong className="money">
                  {money(detail.decision?.payout ?? 0)}
                </strong>{" "}
                needs a handler's sign-off.
              </p>
              <label htmlFor="handler">Handler</label>
              <select
                id="handler"
                value={handlerId}
                onChange={(event) => {
                  setHandlerId(event.target.value);
                }}
                required
              >
                {handlers.map((handler) => (
                  <option key={handler.handler_id} value={handler.handler_id}>
                    {handler.name}
                  </option>
                ))}
              </select>
              <button type="submit" disabled={signingOff || !handlerId}>
                {signingOff ? "Signing off." : "Sign off and pay"}
              </button>
              {signOffError ? (
                <p className="error" role="alert">
                  {signOffError}
                </p>
              ) : null}
            </form>
          ) : null}
        </aside>
      </div>
    </section>
  );
}
