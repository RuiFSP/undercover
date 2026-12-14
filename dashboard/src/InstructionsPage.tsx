import { useEffect, useState } from "react";
import { fetchInstructions } from "./api";
import type { Instructions } from "./types";

export function InstructionsPage() {
  const [instructions, setInstructions] = useState<Instructions | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void fetchInstructions()
      .then((data) => {
        if (active) {
          setInstructions(data);
        }
      })
      .catch(() => {
        if (active) {
          setError("Could not load the instructions.");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section aria-labelledby="instructions-heading">
      <div className="page-head">
        <div>
          <p className="eyebrow">Configuration</p>
          <h2 id="instructions-heading">Agent instructions</h2>
        </div>
        <p className="muted">Read only</p>
      </div>
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {!error && instructions === null ? (
        <p className="notice">Loading the instructions.</p>
      ) : null}
      {!error && instructions !== null ? (
        <div className="instructions-grid">
          <section
            className="panel"
            aria-labelledby="queue-instructions-heading"
          >
            <h3 id="queue-instructions-heading">Running the queue</h3>
            <div className="instructions">{instructions.queue}</div>
          </section>
          <section
            className="panel"
            aria-labelledby="claim-instructions-heading"
          >
            <h3 id="claim-instructions-heading">Working a claim</h3>
            <div className="instructions">{instructions.claim}</div>
          </section>
        </div>
      ) : null}
    </section>
  );
}
