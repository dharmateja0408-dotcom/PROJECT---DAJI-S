import { useEffect, useState } from "react";
import { getBackendHealth } from "../lib/api";

type BackendState = "checking" | "online" | "offline";

export default function BackendStatus() {
  const [status, setStatus] = useState<BackendState>("checking");

  useEffect(() => {
    let active = true;

    const checkBackend = async () => {
      try {
        await getBackendHealth();

        if (active) setStatus("online");
      } catch {
        if (active) setStatus("offline");
      }
    };

    void checkBackend();

    const interval = window.setInterval(() => {
      void checkBackend();
    }, 15000);

    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  const labels: Record<BackendState, string> = {
    checking: "Checking backend...",
    online: "DAJIS backend connected",
    offline: "Backend unavailable",
  };

  return (
    <div className={`system-status backend-status ${status}`}>
      <span className="status-dot" />
      {labels[status]}
    </div>
  );
}
