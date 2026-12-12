import { useEffect, useState } from "react";
import { fetchInstructions } from "./api";

export function InstructionsPage() {
  const [instructions, setInstructions] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void fetchInstructions()
      .then((data) => {
        if (active) {
          setInstructions(data.instructions);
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
        <div className="panel instructions">{instructions}</div>
      ) : null}
    </section>
  );
}
