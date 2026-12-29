import { createContext, useEffect, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { syncCacheWithSettings } from "../lib/cache";
import type { Modes } from "../types";

/** Consumed via the useModes hook (providers/useModes.ts). */
export const ModesContext = createContext<Modes | undefined>(undefined);

/** False while the modes call is in flight. Cached AI results wait for it, because they
 *  may have been saved under other settings. */
export const ModesSettledContext = createContext(true);

/** Fetches /config/modes once per app load (in-memory only — must reflect env
 *  changes on reload). On failure modes stay undefined and StatusBadge renders
 *  nothing, so no view ever breaks on this call. */
export function ModesProvider({ children }: { children: ReactNode }) {
  const [modes, setModes] = useState<Modes | undefined>(undefined);
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    api.modes()
      .then((m) => { syncCacheWithSettings(JSON.stringify(m)); setModes(m); }, () => undefined)
      .finally(() => setSettled(true));
  }, []);
  return (
    <ModesContext.Provider value={modes}>
      <ModesSettledContext.Provider value={settled}>{children}</ModesSettledContext.Provider>
    </ModesContext.Provider>
  );
}
