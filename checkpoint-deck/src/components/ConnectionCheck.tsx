import { useState } from "react";
import { ButtonItem, PanelSectionRow } from "@decky/ui";
import { testConnection } from "../api/callables";
import { capture } from "../events/capture";
import { setShared } from "../state/shared";
import { CONN_CHECK, VER_CHECKING } from "../texts";
import { describePing } from "../utils/describe";
import { Note } from "./ui";

/** «Probar conexión»: estado (`ping`, `busy`) y acción; al terminar guarda en línea/compatibilidad en el estado compartido. */
export async function runConnectionCheck(
  setPing: (v: string | null) => void,
  setBusy: (v: boolean) => void,
  deps: { run: typeof testConnection; onError: (e: unknown) => void } = { run: testConnection, onError: capture("probar la conexión") },
): Promise<void> {
  setBusy(true);
  setPing(VER_CHECKING);
  try {
    const p = await deps.run();
    setPing(describePing(p));
    setShared({ ...(p.result === "connection" ? { online: false } : p.result === "ok" ? { online: true } : {}), ...(p.compat ? { compat: p.compat } : {}) });
  } catch (e) {
    setPing(null); // sin esto «Comprobando…» se quedaba para siempre
    deps.onError(e);
  } finally {
    setBusy(false);
  }
}

export function useConnectionCheck() {
  const [ping, setPing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return { ping, busy, check: () => runConnectionCheck(setPing, setBusy), reset: () => setPing(null) };
}

/** Filas de Ajustes e Inicio: el botón y, debajo, el resultado. `disabled` añade bloqueos de la vista (p. ej. otra acción en curso). */
export function ConnectionCheck({ check, ping, disabled }: { check: () => void; ping: string | null; disabled: boolean }) {
  return (
    <>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={disabled} onClick={check}>
          {CONN_CHECK}
        </ButtonItem>
      </PanelSectionRow>
      {ping && (
        <Note kind="status">{ping}</Note>
      )}
    </>
  );
}
