import { useEffect, useState } from "react";
import { toaster } from "@decky/api";
import { reportError } from "../api/callables";
import { CrashItem, CrashWatch, startCrashWatch } from "./crashwatch";

// ---- captura de fallos (mismo patrón que el hub: crashwatch + avisos con detalles saneados) ----
// Error global, promesa rechazada o llamada al backend que falla: aviso en el panel y línea en el log de Decky.
let watch: CrashWatch | null = null;
let crashes: CrashItem[] = [];
const crashListeners = new Set<(c: CrashItem[]) => void>();

export const pickerListeners = new Set<() => void>(); // formularios abiertos que esperan el fallo conocido del selector de Decky

export function startCapture(): void {
  if (watch) return;
  watch = startCrashWatch(window, {
    onChange: (l) => {
      crashes = l;
      crashListeners.forEach((f) => f(l));
    },
    onPickerError: () => pickerListeners.forEach((f) => f()),
    // Al log de Decky; si el propio envío falla no se reporta (evita el bucle)
    onReport: (it) => {
      reportError(it.details).catch(() => undefined);
      toaster.toast({ title: "Checkpoint: fallo detectado", body: "Mira «Fallos detectados» en Inicio" });
    },
  });
}

export function stopCapture(): void {
  watch?.stop();
  watch = null;
  crashes = [];
  crashListeners.clear();
}

/** Para `.catch(...)` de cualquier llamada: antes se tragaba con `() => undefined`; ahora se ve y se registra. */
export const capture = (context: string) => (e: unknown) => {
  const src = (e && typeof e === "object" ? e : { message: e }) as { name?: string; message?: unknown; stack?: string };
  const err = new Error(`${context}: ${String(src.message ?? "")}`);
  err.name = src.name || "Error";
  err.stack = src.stack;
  watch?.report(err);
};

export function useCrashes(): [CrashItem[], (id: number) => void] {
  const [items, setItems] = useState<CrashItem[]>(crashes);
  useEffect(() => {
    crashListeners.add(setItems);
    setItems(crashes);
    return () => {
      crashListeners.delete(setItems);
    };
  }, []);
  return [items, (id) => watch?.dismiss(id)];
}
