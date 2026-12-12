import { useEffect, useState } from "react";
import { ClaimPage } from "./ClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { QueuePage } from "./QueuePage";

type Route =
  | { page: "queue" }
  | { page: "claim"; claimId: string }
  | { page: "instructions" };

function routeFromHash(hash: string): Route {
  const path = hash.replace(/^#/, "");
  if (path.startsWith("/claims/")) {
    return {
      page: "claim",
      claimId: decodeURIComponent(path.slice("/claims/".length)),
    };
  }
  if (path === "/instructions") {
    return { page: "instructions" };
  }
  return { page: "queue" };
}

export function App() {
  const [route, setRoute] = useState<Route>(() =>
    routeFromHash(window.location.hash),
  );

  useEffect(() => {
    const handleHashChange = () => {
      setRoute(routeFromHash(window.location.hash));
    };
    window.addEventListener("hashchange", handleHashChange);
    return () => {
      window.removeEventListener("hashchange", handleHashChange);
    };
  }, []);

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <h1>UnderCover</h1>
          <p>Claims, handled with care.</p>
        </div>
        <nav aria-label="Main">
          <a
            href="#/"
            aria-current={
              route.page === "queue" || route.page === "claim"
                ? "page"
                : undefined
            }
          >
            Queue
          </a>
          <a
            href="#/instructions"
            aria-current={route.page === "instructions" ? "page" : undefined}
          >
            Agent instructions
          </a>
        </nav>
      </header>
      <main>
        {route.page === "queue" ? <QueuePage /> : null}
        {route.page === "claim" ? <ClaimPage claimId={route.claimId} /> : null}
        {route.page === "instructions" ? <InstructionsPage /> : null}
      </main>
    </div>
  );
}
