import { useEffect } from "react";

export function usePolling(
  load: (isActive: () => boolean) => Promise<void>,
): void {
  useEffect(() => {
    let active = true;
    const isActive = () => active;
    const run = () => {
      void load(isActive);
    };
    run();
    const timer = window.setInterval(run, 2000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [load]);
}
