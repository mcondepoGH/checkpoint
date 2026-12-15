import { ButtonItem, Field, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { State } from "../api/types";
import { ConnectionCheck } from "../components/ConnectionCheck";
import { Note, TYPE, ValidatedField } from "../components/ui";
import { SAVES_LOOKUP_HELP, SAVES_LOOKUP_LABEL, SAVES_TITLE, SHOW_UNCONFIGURED_HELP, SHOW_UNCONFIGURED_LABEL } from "../texts";
import { NAME_HELP, describe, mmss } from "../utils/describe";
import { Ctx } from "./ctx";

function LinkStatusRow({ state }: { state: State }) {
  return (
    <PanelSectionRow>
      <Field label="Estado">{describe(state)}</Field>
    </PanelSectionRow>
  );
}

// ---- Ajustes ----
export function SettingsTab(p: {
  ctx: Ctx;
  url: string;
  setUrl: (v: string) => void;
  urlError: string | null;
  name: string;
  setName: (v: string) => void;
  nameError: string | null;
  busy: boolean;
  saveName: () => void;
  showUnconfigured: boolean;
  changeShowUnconfigured: (on: boolean) => void;
  lookup: boolean;
  changeLookup: (on: boolean) => void;
  link: () => void;
  check: () => void;
  ping: string | null;
  askUnlink: () => void;
}) {
  const { state } = p.ctx;
  const waiting = state.status === "waiting";
  const linked = state.status === "linked";
  return (
    <>
      <PanelSection title="Juegos">
        <PanelSectionRow>
          <ToggleField label={SHOW_UNCONFIGURED_LABEL} description={SHOW_UNCONFIGURED_HELP} checked={p.showUnconfigured} onChange={p.changeShowUnconfigured} />
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title={SAVES_TITLE}>
        <PanelSectionRow>
          <ToggleField label={SAVES_LOOKUP_LABEL} description={SAVES_LOOKUP_HELP} checked={p.lookup} onChange={p.changeLookup} />
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title="Hub">
        <ValidatedField label="Dirección del hub" description="Por ejemplo http://192.168.1.10:8088" value={p.url} disabled={waiting} onChange={p.setUrl} error={p.urlError} />
      </PanelSection>
      <PanelSection title="Este dispositivo">
        <ValidatedField label="Nombre de este dispositivo" description={NAME_HELP} value={p.name} disabled={waiting} onChange={p.setName} error={p.nameError} />
        {!waiting && p.name !== state.device_name && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={p.busy} onClick={p.saveName}>
              Guardar nombre
            </ButtonItem>
          </PanelSectionRow>
        )}
        {linked && state.name_changed && (
          <Note kind="info">
            Has cambiado el nombre, pero el nombre de este dispositivo en el hub se cambia desde el hub: no se renombra solo. La clave sigue valiendo.
          </Note>
        )}
      </PanelSection>
      <PanelSection title="Vinculación">
        <LinkStatusRow state={state} />
        {!waiting && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={p.busy} onClick={p.link}>
              {linked ? "Volver a vincular" : "Vincular con el hub"}
            </ButtonItem>
          </PanelSectionRow>
        )}
        {linked && (
          <>
            <ConnectionCheck check={p.check} ping={p.ping} disabled={p.busy} />
            <PanelSectionRow>
              <ButtonItem layout="below" disabled={p.busy} onClick={p.askUnlink}>
                Desvincular
              </ButtonItem>
            </PanelSectionRow>
            <Note kind="help">Desvincular solo borra la clave de esta Deck. La revocación real se hace en el hub (Dispositivos).</Note>
          </>
        )}
      </PanelSection>
    </>
  );
}

// ---- Vincular (Inicio sin vincular o esperando) ----
export function PairingForm(p: {
  state: State;
  url: string;
  setUrl: (v: string) => void;
  urlError: string | null;
  name: string;
  setName: (v: string) => void;
  nameError: string | null;
  busy: boolean;
  link: () => void;
  cancel: () => void;
}) {
  const { state } = p;
  const waiting = state.status === "waiting";
  return (
    <PanelSection title={waiting ? "Vinculación" : "Vincular con el hub"}>
      <LinkStatusRow state={state} />
      {!waiting && (
        <>
          <ValidatedField label="Dirección del hub" description="Por ejemplo http://192.168.1.10:8088" value={p.url} onChange={p.setUrl} error={p.urlError} />
          <ValidatedField label="Nombre de este dispositivo" description={NAME_HELP} value={p.name} onChange={p.setName} error={p.nameError} />
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={p.busy} onClick={p.link}>
              Vincular con el hub
            </ButtonItem>
          </PanelSectionRow>
        </>
      )}
      {waiting && (
        <>
          <PanelSectionRow>
            <div style={{ textAlign: "center" }}>
              <div>Comprueba que este código coincide con el del hub y acepta allí:</div>
              <div style={{ ...TYPE.code, letterSpacing: "0.15em", whiteSpace: "nowrap" }}>{state.code}</div>
              <div>Caduca en {mmss(state.seconds_left ?? 0)}</div>
              {state.retrying && <div>Sin conexión con el hub, reintentando…</div>}
            </div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={p.cancel}>
              Cancelar
            </ButtonItem>
          </PanelSectionRow>
        </>
      )}
    </PanelSection>
  );
}
