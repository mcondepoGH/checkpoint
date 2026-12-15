// Piezas visuales del panel por pestañas (solo presentación; la lógica está en panel.ts). Componentes de @decky/ui: el foco
// de mando lo dan DialogButton y Focusable. Cada insignia lleva forma (icono) + color + texto: el color solo nunca dice nada.
import { ReactNode, useEffect, useRef } from "react";
import { ConfirmModal, DialogButton, Field, Focusable, ButtonItem, PanelSectionRow, TextField, showModal } from "@decky/ui";
import { toaster } from "@decky/api";
import { FaCheckCircle, FaExclamationTriangle, FaInfoCircle, FaLock, FaTimesCircle } from "react-icons/fa";
import { LONG_TEXT_STYLE, tabScrollLeft } from "../utils/panel";
import type { Badge as BadgeData, Banner, ProgressRow, TabDot } from "../utils/panel";
import { ToastKind, toastDuration } from "../events/autosync";
import { CANCEL, LOCKED_TAB_LABEL, TAB_DOT_ATTENTION, TAB_DOT_UPDATE, TAB_LABELS, TAB_ORDER, TONE_ICON, TabId, Tone } from "../texts";

export const TONE_COLOR: Record<Tone, string> = { ok: "#52c98f", info: "#6cb8ff", warn: "#f2bd4b", err: "#ff9d94", nf: "#93a1b2" };
// Colores con nombre (fuera de ui.tsx no hay hex literales)
export const INK = "#0e141b";
export const ACCENT = "#1a73c9";
export const WHITE = "#fff";
export const LINE = "#ffffff22";
export const PANEL_OFF = "#161c24";
export const TEXT_OFF = "#c9d3dd";
const TONE_BG: Record<Tone, string> = { ok: "#52c98f22", info: "#6cb8ff22", warn: "#f2bd4b22", err: "#ff9d9422", nf: "#93a1b222" };

// Texto que se parte en varias líneas (direcciones y rutas largas) en vez de cortarse
export const WRAP = { whiteSpace: "normal", overflowWrap: "anywhere" } as const;

// Escala tipográfica: em sobre la letra de Decky/Steam, solo pesos 400 y 700. Los títulos de sección nativos de Decky no se tocan.
export const TYPE = {
  title: { fontSize: "1.2em", fontWeight: 700 },
  subtitle: { fontSize: "1.1em", fontWeight: 700 },
  normal: { fontSize: "1em", fontWeight: 400 },
  help: { fontSize: "0.9em", fontWeight: 400 },
  label: { fontSize: "0.85em", fontWeight: 700 },
  mono: { fontSize: "0.85em", fontWeight: 400, fontFamily: "monospace" },
  code: { fontSize: "2.5em", fontWeight: 700 }, // 3em con letterSpacing no cabe en una línea en el panel (~278 px)
} as const;
// Espaciado (px) para gaps, márgenes y padding
export const SPACE = { sm: 4, md: 8, lg: 16 } as const;

export const MONO = { ...WRAP, ...TYPE.mono } as const;
export const MUTED = { ...WRAP, ...TYPE.help, opacity: 0.75 } as const;

/** Texto largo completo (aviso, fallo): salta de línea, sin elipsis, y con scroll de mando si pasa de `LONG_TEXT_MAX_HEIGHT`. */
export function LongText({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <Focusable style={LONG_TEXT_STYLE} aria-label={label}>
      {children}
    </Focusable>
  );
}

/** Fila de texto suelto: parte líneas largas y lleva el role de su tipo (error → alert, status → status, info y help → ninguno; help con el estilo de ayuda). */
export function Note({ kind, children }: { kind: "error" | "status" | "info" | "help"; children?: ReactNode }) {
  return (
    <PanelSectionRow>
      <div role={kind === "error" ? "alert" : kind === "status" ? "status" : undefined} style={kind === "help" ? MUTED : WRAP}>{children}</div>
    </PanelSectionRow>
  );
}

/** Texto de ayuda y, debajo, un botón. `description` (opcional) va en el propio botón. */
export function HelpButtonRow({ help, label, onClick, disabled, description }: { help: ReactNode; label: ReactNode; onClick: () => void; disabled?: boolean; description?: ReactNode }) {
  return (
    <>
      <Note kind="info">{help}</Note>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={disabled} onClick={onClick} description={description}>
          {label}
        </ButtonItem>
      </PanelSectionRow>
    </>
  );
}

/** TextField con su línea de error (Note error) debajo; `onChange` recibe el texto. */
export function ValidatedField({ label, description, value, disabled, onChange, error }: { label: string; description?: string; value: string; disabled?: boolean; onChange: (v: string) => void; error: string | null }) {
  return (
    <>
      <PanelSectionRow>
        <TextField label={label} description={description} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
      </PanelSectionRow>
      {error && <Note kind="error">{error}</Note>}
    </>
  );
}

/** Campo con descripción e insignia a la derecha; `label` por defecto es el texto de la insignia. */
export function BadgeField({ badge, description, label }: { badge: BadgeData; description: ReactNode; label?: ReactNode }) {
  return (
    <PanelSectionRow>
      <Field label={label ?? badge.label} description={description} focusable>
        <StatusBadge badge={badge} />
      </Field>
    </PanelSectionRow>
  );
}

/** Ruta en monoespaciada que parte líneas y se selecciona entera; `label` la precede en gris. */
export function PathRow({ label, path }: { label?: ReactNode; path: ReactNode }) {
  const mono = <div style={{ ...MONO, userSelect: "all" }}>{path}</div>;
  if (label === undefined) return mono;
  return (
    <div style={{ width: "100%" }}>
      <div style={MUTED}>{label}</div>
      {mono}
    </div>
  );
}

export function StatusBadge({ badge }: { badge: BadgeData }) {
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: SPACE.sm,
        boxSizing: "border-box",
        flex: "0 0 auto",
        padding: `${SPACE.sm}px ${SPACE.md}px`,
        lineHeight: 1.3,
        verticalAlign: "middle",
        borderRadius: 999,
        border: `1px solid ${TONE_COLOR[badge.tone]}`,
        background: TONE_BG[badge.tone],
        color: TONE_COLOR[badge.tone],
        ...TYPE.label,
        whiteSpace: "nowrap",
      }}
    >
      <span aria-hidden="true">{TONE_ICON[badge.tone]}</span>
      {badge.label}
    </span>
  );
}

// ---- toasts: de Decky solo se controlan título, cuerpo, icono y duración; el nivel se dice con el icono ----
const KIND_ICON: Record<ToastKind, ReactNode> = {
  ok: <FaCheckCircle color={TONE_COLOR.ok} />,
  info: <FaInfoCircle color={TONE_COLOR.info} />,
  warn: <FaExclamationTriangle color={TONE_COLOR.warn} />,
  error: <FaTimesCircle color={TONE_COLOR.err} />,
};
export function showToast(kind: ToastKind, body: string, title = "Checkpoint"): void {
  toaster.toast({ title, body, icon: KIND_ICON[kind], duration: toastDuration(kind) });
}

/** Modal de confirmación con «Cancelar»; `onOK` se ejecuta al aceptar. */
export function confirm(c: { title: string; description: string; ok: string }, onOK: () => void): void {
  showModal(<ConfirmModal strTitle={c.title} strDescription={c.description} strOKButtonText={c.ok} strCancelButtonText={CANCEL} onOK={onOK} />);
}

// ---- pestañas ----
const dotStyle = {
  position: "absolute",
  top: 2,
  right: 2,
  minWidth: 16,
  height: 16,
  borderRadius: 8,
  ...TYPE.label,
  lineHeight: "16px",
  textAlign: "center",
  color: INK,
} as const;
function Dot({ dot }: { dot: TabDot }) {
  // El contador va en línea tras la etiqueta; «!» y «↑» siguen en la esquina
  if (dot.kind === "count") return <span role="img" aria-label={dot.label} style={{ ...dotStyle, position: "static", display: "inline-block", marginLeft: SPACE.sm, verticalAlign: "middle", background: TONE_COLOR.warn, padding: `0 ${SPACE.sm}px` }}>{dot.n}</span>;
  if (dot.kind === "attention") return <span role="img" aria-label={TAB_DOT_ATTENTION} style={{ ...dotStyle, background: TONE_COLOR.warn }}>!</span>;
  return <span role="img" aria-label={TAB_DOT_UPDATE} style={{ ...dotStyle, background: TONE_COLOR.info }}>↑</span>;
}

export function TabBar({ tab, onTab, disabled, dots }: { tab: TabId; onTab: (t: TabId) => void; disabled: (t: TabId) => boolean; dots: (t: TabId) => TabDot | null }) {
  const bar = useRef<HTMLElement | null>(null);
  // Centra la pestaña en la barra (solo horizontal: no mueve el panel). Sin scroll si caben todas; la primera queda a 0.
  const centerBtn = (btn: HTMLElement | null | undefined, smooth: boolean) => {
    const el = bar.current;
    if (!el || !btn) return;
    el.scrollTo({ left: tabScrollLeft(btn.offsetLeft, btn.offsetWidth, el.clientWidth, el.scrollWidth), behavior: smooth ? "smooth" : "auto" });
  };
  const center = (id: TabId, smooth: boolean) => centerBtn(bar.current?.querySelector<HTMLElement>(`[data-tab="${id}"]`), smooth);
  const first = useRef(true);
  // Cualquier cambio de pestaña (toque, L1 / R1, mando) deja la activa a la vista
  useEffect(() => {
    center(tab, !first.current);
    first.current = false;
  }, [tab]);
  return (
    <Focusable
      flow-children="row"
      ref={bar as never}
      onFocus={(e: { target: EventTarget }) => centerBtn((e.target as HTMLElement).closest?.("[data-tab]") as HTMLElement | null, true)} // foco de mando sobre una pestaña a medias
      style={{ position: "relative", display: "flex", gap: SPACE.sm, overflowX: "auto", overflowY: "hidden", scrollbarWidth: "none", padding: `${SPACE.sm}px 0 ${SPACE.md}px` }}
    >
      {TAB_ORDER.map((id) => {
        const dot = dots(id);
        const on = tab === id;
        const off = disabled(id);
        return (
          <DialogButton
            key={id}
            data-tab={id}
            disabled={off}
            onClick={() => onTab(id)}
            aria-selected={on}
            style={{
              position: "relative",
              flex: "0 0 auto",
              width: "auto",
              minWidth: 0,
              height: 44,
              padding: `0 ${SPACE.lg}px`,
              ...TYPE.normal,
              fontWeight: on ? 700 : 400,
              // Desactivada: fondo oscuro y gris claro (≈ 9:1); opacity 1 anula la atenuación de DialogButton desactivado
              opacity: 1,
              background: on ? ACCENT : off ? PANEL_OFF : undefined,
              color: on ? WHITE : off ? TEXT_OFF : undefined,
              borderBottom: on ? `3px solid ${WHITE}` : "3px solid transparent",
            }}
          >
            {TAB_LABELS[id]}
            {off && <span role="img" aria-label={LOCKED_TAB_LABEL} style={{ marginLeft: SPACE.sm, verticalAlign: "middle" }}><FaLock size={12} /></span>}
            {dot && <Dot dot={dot} />}
          </DialogButton>
        );
      })}
    </Focusable>
  );
}

// ---- avisos fijos ----
/** Bloque con borde izquierdo de color; `filled` añade fondo y relleno (avisos). `title` va con el tipo Título. */
export function Callout({ tone, title, filled, role, children }: { tone: Tone; title?: ReactNode; filled?: boolean; role?: string; children?: ReactNode }) {
  return (
    <div role={role} style={{ ...WRAP, borderLeft: `4px solid ${TONE_COLOR[tone]}`, ...(filled ? { background: TONE_BG[tone], borderRadius: 4, padding: SPACE.md } : { paddingLeft: SPACE.md }) }}>
      {title && <div style={TYPE.title}>{title}</div>}
      {children}
    </div>
  );
}

export function BannerList({ items, onAction }: { items: Banner[]; onAction: (b: Banner) => void }) {
  if (items.length === 0) return null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: SPACE.sm, paddingBottom: SPACE.md }}>
      {items.map((b) => (
        <div key={b.id}>
          <Callout tone={b.tone} filled role={b.tone === "err" ? "alert" : "status"} title={<><span aria-hidden="true" style={{ color: TONE_COLOR[b.tone] }}>{TONE_ICON[b.tone]}</span> {b.title}</>}>
            <div>{b.text}</div>
            {b.action && (
              <DialogButton style={{ marginTop: SPACE.sm, height: 44, width: "100%" }} onClick={() => onAction(b)}>
                {b.action.label}
              </DialogButton>
            )}
          </Callout>
        </div>
      ))}
    </div>
  );
}

// ---- progreso: barra simple (la ProgressBar de Decky se busca por webpack y puede no existir) ----
export function Bar({ pct }: { pct: number }) {
  const v = Math.max(0, Math.min(100, Math.round(pct)));
  return (
    <div role="progressbar" aria-valuenow={v} aria-valuemin={0} aria-valuemax={100} style={{ height: 8, borderRadius: 4, background: LINE, overflow: "hidden" }}>
      <div style={{ width: `${v}%`, height: "100%", background: TONE_COLOR.info }} />
    </div>
  );
}

/** Fila título/valor. En línea: título a la izquierda y valor a la derecha (color del tono, `strong` en negrita). `stacked`: valor bajo el título, centrado, en monoespaciada. */
export function InfoRow({ title, value, tone, strong, stacked }: { title: ReactNode; value: ReactNode; tone?: Tone; strong?: boolean; stacked?: boolean }) {
  const color = tone ? TONE_COLOR[tone] : undefined;
  if (stacked) {
    return (
      <div style={{ textAlign: "center" }}>
        <div style={MUTED}>{title}</div>
        <div style={{ ...TYPE.normal, fontWeight: 700, fontFamily: "monospace", color }}>{value}</div>
      </div>
    );
  }
  return (
    <div role="listitem" style={{ display: "flex", justifyContent: "space-between", gap: SPACE.md, color }}>
      <span style={{ ...WRAP, color: "inherit", ...(strong ? TYPE.subtitle : TYPE.normal) }}>{title}</span>
      <span style={{ whiteSpace: "nowrap" }}>{value}</span>
    </div>
  );
}

const ROW_TONE: Record<ProgressRow["kind"], Tone> = { done: "ok", run: "info", wait: "nf", fail: "err", conflict: "warn", skip: "info", left: "nf" };
export function RunList({ rows }: { rows: ProgressRow[] }) {
  return (
    <div role="list" style={{ display: "flex", flexDirection: "column", gap: SPACE.sm }}>
      {rows.map((r) => (
        <InfoRow key={r.id} title={r.name} value={r.text} tone={ROW_TONE[r.kind]} strong={r.kind === "run"} />
      ))}
    </div>
  );
}
