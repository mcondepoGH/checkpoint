import { getState } from "../api/callables";
import { showToast } from "../components/ui";
import { capture } from "../events/capture";
import { LINKED_TOAST } from "../texts";
import { setShared } from "./shared";

// ---- vinculación recién hecha: toast y primera sincronización pendiente ----
let pairTimer: ReturnType<typeof setInterval> | null = null;
export function stopPairWatch(): void {
  if (pairTimer) clearInterval(pairTimer);
  pairTimer = null;
}
/** Mientras se espera la aceptación en el hub; al aceptarse avisa y, si la Deck no estaba vinculada antes, marca la primera sincronización. */
export function trackPairing(wasLinked: boolean): void {
  if (pairTimer) return;
  pairTimer = setInterval(() => {
    getState()
      .then((s) => {
        if (s.status === "waiting") return;
        stopPairWatch();
        if (s.status !== "linked") return;
        setShared({ online: true, ...(wasLinked ? {} : { firstSync: true, summary: null }) });
        showToast("ok", LINKED_TOAST);
      })
      .catch(capture("estado de la vinculación"));
  }, 1500);
}
