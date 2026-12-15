// Imitación sencilla de @decky/ui (solo lo que usa src/): sin foco de mando, solo para ver maquetación, textos y flujo.
import { cloneElement, forwardRef } from "react";
import type { CSSProperties, ChangeEvent, ReactElement, ReactNode } from "react";
import { createRoot } from "react-dom/client";

const ROW: CSSProperties = { padding: "6px 0" };
const LABEL: CSSProperties = { fontSize: 14 };
const DESC: CSSProperties = { fontSize: 12, opacity: 0.7, marginTop: 2 };
const BTN: CSSProperties = { background: "#3d4450", color: "#fff", border: 0, borderRadius: 2, padding: "10px 16px", font: "inherit", cursor: "pointer", width: "100%" };

export const staticClasses = { Title: "title" };
export const GamepadButton = { BUMPER_LEFT: 5, BUMPER_RIGHT: 6 } as const;

export function PanelSection({ title, children }: { title?: ReactNode; children?: ReactNode }) {
  return (
    <section style={{ margin: "8px 0" }}>
      {title && <div style={{ fontSize: 12, fontWeight: 700, textTransform: "uppercase", opacity: 0.8, padding: "4px 0" }}>{title}</div>}
      {children}
    </section>
  );
}
export const PanelSectionRow = ({ children }: { children?: ReactNode }) => <div style={ROW}>{children}</div>;

// Focusable: DOM normal. `onButtonDown` y las demás props de mando se descartan (aquí no hay mando).
export const Focusable = forwardRef<HTMLDivElement, { children?: ReactNode; style?: CSSProperties; [k: string]: unknown }>(function Focusable({ children, style, ...rest }, ref) {
  const dom: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(rest)) if (k.startsWith("aria-") || k.startsWith("data-") || k === "className" || k === "onClick") dom[k] = v;
  return (
    <div ref={ref} style={style} {...dom}>
      {children}
    </div>
  );
});

export function DialogButton({ children, style, onClick, disabled, ...rest }: { children?: ReactNode; style?: CSSProperties; onClick?: () => void; disabled?: boolean; [k: string]: unknown }) {
  const dom: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(rest)) if (k.startsWith("aria-") || k.startsWith("data-")) dom[k] = v;
  return (
    <button {...dom} disabled={disabled} onClick={onClick} style={{ ...BTN, opacity: disabled ? 0.5 : 1, ...style }}>
      {children}
    </button>
  );
}

export function ButtonItem({ children, description, onClick, disabled }: { children?: ReactNode; description?: ReactNode; onClick?: () => void; disabled?: boolean; layout?: string }) {
  return (
    <div>
      <button disabled={disabled} onClick={onClick} style={{ ...BTN, opacity: disabled ? 0.5 : 1 }}>
        {children}
      </button>
      {description && <div style={DESC}>{description}</div>}
    </div>
  );
}

export function Field({ label, description, children }: { label?: ReactNode; description?: ReactNode; children?: ReactNode; focusable?: boolean }) {
  return (
    <div>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "2px 8px", alignItems: "center" }}>
        <div style={{ ...LABEL, flex: "0 1 auto", minWidth: 0 }}>{label}</div>
        <div style={{ fontSize: 13, opacity: 0.85, flex: "1 1 auto", minWidth: 0, textAlign: "right", wordBreak: "normal" }}>{children}</div>
      </div>
      {description && <div style={DESC}>{description}</div>}
    </div>
  );
}

export function ToggleField({ label, description, checked, disabled, onChange }: { label?: ReactNode; description?: ReactNode; checked: boolean; disabled?: boolean; onChange?: (v: boolean) => void }) {
  return (
    <label style={{ display: "block", opacity: disabled ? 0.5 : 1 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={LABEL}>{label}</span>
        <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange?.(e.target.checked)} />
      </div>
      {description && <div style={DESC}>{description}</div>}
    </label>
  );
}

export function TextField({ label, description, value, disabled, onChange }: { label?: ReactNode; description?: ReactNode; value?: string; disabled?: boolean; onChange?: (e: ChangeEvent<HTMLInputElement>) => void; [k: string]: unknown }) {
  return (
    <label style={{ display: "block" }}>
      <div style={LABEL}>{label}</div>
      <input value={value ?? ""} disabled={disabled} onChange={onChange} style={{ width: "100%", boxSizing: "border-box", background: "#0e141b", color: "#fff", border: "1px solid #3d4450", padding: 8, font: "inherit" }} />
      {description && <div style={DESC}>{description}</div>}
    </label>
  );
}

interface ConfirmProps { strTitle?: ReactNode; strDescription?: ReactNode; strOKButtonText?: ReactNode; strCancelButtonText?: ReactNode; onOK?: () => void; onCancel?: () => void; closeModal?: () => void }
export function ConfirmModal({ strTitle, strDescription, strOKButtonText = "Aceptar", strCancelButtonText = "Cancelar", onOK, onCancel, closeModal }: ConfirmProps) {
  return (
    <div style={{ background: "#23262e", color: "#fff", padding: 20, borderRadius: 8, width: 320, boxShadow: "0 8px 32px #000" }}>
      <h3 style={{ margin: "0 0 8px" }}>{strTitle}</h3>
      <div style={{ opacity: 0.85, marginBottom: 16 }}>{strDescription}</div>
      <div style={{ display: "flex", gap: 8 }}>
        <DialogButton onClick={() => { onCancel?.(); closeModal?.(); }}>{strCancelButtonText}</DialogButton>
        <DialogButton onClick={() => { onOK?.(); closeModal?.(); }}>{strOKButtonText}</DialogButton>
      </div>
    </div>
  );
}

/** Monta el modal sobre la página y le inyecta `closeModal`, como Decky. */
export function showModal(el: ReactElement<ConfirmProps>): { Close: () => void } {
  const back = document.createElement("div");
  back.style.cssText = "position:fixed;inset:0;background:#000a;display:flex;align-items:center;justify-content:center;z-index:9000";
  document.body.appendChild(back);
  const root = createRoot(back);
  const close = () => {
    document.removeEventListener("keydown", onKey);
    root.unmount();
    back.remove();
  };
  // Escape hace de botón B de Steam: cierra como «Cancelar»
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "Escape") return;
    el.props.onCancel?.();
    close();
  };
  document.addEventListener("keydown", onKey);
  root.render(cloneElement(el, { closeModal: close }));
  return { Close: close };
}

