// Imitación de @decky/api para el navegador: `callable` habla con el backend falso y `toaster` pinta un aviso en la esquina.
import { createElement } from "react";
import { createRoot } from "react-dom/client";
import type { ReactNode } from "react";
import { makeBackend } from "./backend";
import type { Estado } from "./backend";

let backend = makeBackend("vinculado");
export function setEstado(e: Estado): void {
  backend = makeBackend(e);
}

export function callable<_A extends unknown[], R>(name: string): (...args: _A) => Promise<R> {
  return (...args) => backend.call(name, args) as Promise<R>;
}

export const FileSelectionType = { FILE: 0, FOLDER: 1 } as const;
export async function openFilePicker(_type: number, start: string): Promise<{ path: string; realpath: string }> {
  const p = `${start || "/home/deck"}/Saves`;
  return { path: p, realpath: p };
}

interface Toast { title: ReactNode; body: ReactNode; icon?: ReactNode; duration?: number }
function host(): HTMLElement {
  let h = document.getElementById("toasts");
  if (!h) {
    h = document.createElement("div");
    h.id = "toasts";
    h.style.cssText = "position:fixed;right:12px;bottom:12px;display:flex;flex-direction:column;gap:8px;z-index:9999;width:300px";
    document.body.appendChild(h);
  }
  return h;
}
export const toaster = {
  toast(t: Toast) {
    const el = document.createElement("div");
    el.style.cssText = "background:#23262e;color:#fff;border-radius:8px;padding:10px 12px;box-shadow:0 4px 16px #000a;display:flex;gap:10px;align-items:flex-start";
    host().appendChild(el);
    const root = createRoot(el);
    root.render(createElement("div", { style: { display: "flex", gap: 10 } }, t.icon, createElement("div", null, createElement("strong", null, t.title), createElement("div", { style: { opacity: 0.85 } }, t.body))));
    setTimeout(() => {
      root.unmount();
      el.remove();
    }, t.duration ?? 5000);
  },
};

export const definePlugin = <T,>(f: () => T): T => f();
