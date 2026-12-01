import { ButtonItem, Field, PanelSection, PanelSectionRow, TextField, ToggleField } from "@decky/ui";
import { State } from "../api/types";
import { SAVES_LOOKUP_HELP, SAVES_LOOKUP_LABEL, SAVES_TITLE, SHOW_UNCONFIGURED_HELP, SHOW_UNCONFIGURED_LABEL } from "../texts";
import { NAME_HELP, describe, mmss } from "../utils/describe";
import { Ctx } from "./ctx";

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
        <PanelSectionRow>
          <TextField label="Dirección del hub" description="Por ejemplo http://192.168.1.10:8088" value={p.url} disabled={waiting} onChange={(e) => p.setUrl(e.target.value)} />
        </PanelSectionRow>
        {p.urlError && <PanelSectionRow>{p.urlError}</PanelSectionRow>}
      </PanelSection>
      <PanelSection title="Este dispositivo">
        <PanelSectionRow>
          <TextField label="Nombre de este dispositivo" description={NAME_HELP} value={p.name} disabled={waiting} onChange={(e) => p.setName(e.target.value)} />
        </PanelSectionRow>
        {p.nameError && <PanelSectionRow>{p.nameError}</PanelSectionRow>}
        {!waiting && p.name !== state.device_name && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={p.busy} onClick={p.saveName}>
              Guardar nombre
            </ButtonItem>
          </PanelSectionRow>
        )}
        {linked && state.name_changed && (
          <PanelSectionRow>
            Has cambiado el nombre, pero el nombre de este dispositivo en el hub se cambia desde el hub: no se renombra solo. La clave sigue valiendo.
          </PanelSectionRow>
        )}
      </PanelSection>
      <PanelSection title="Vinculación">
        <PanelSectionRow>
          <Field label="Estado">{describe(state)}</Field>
        </PanelSectionRow>
        {!waiting && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={p.busy} onClick={p.link}>
              {linked ? "Volver a vincular" : "Vincular con el hub"}
            </ButtonItem>
          </PanelSectionRow>
        )}
        {linked && (
          <>
            <PanelSectionRow>
              <ButtonItem layout="below" disabled={p.busy} onClick={p.check}>
                Probar conexión
              </ButtonItem>
            </PanelSectionRow>
            {p.ping && <PanelSectionRow>{p.ping}</PanelSectionRow>}
            <PanelSectionRow>
              <ButtonItem layout="below" disabled={p.busy} onClick={p.askUnlink}>
                Desvincular
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>Desvincular solo borra la clave de esta Deck. La revocación real se hace en el hub (Dispositivos).</PanelSectionRow>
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
      <PanelSectionRow>
        <Field label="Estado">{describe(state)}</Field>
      </PanelSectionRow>
      {!waiting && (
        <>
          <PanelSectionRow>
            <TextField label="Dirección del hub" description="Por ejemplo http://192.168.1.10:8088" value={p.url} onChange={(e) => p.setUrl(e.target.value)} />
          </PanelSectionRow>
          {p.urlError && <PanelSectionRow>{p.urlError}</PanelSectionRow>}
          <PanelSectionRow>
            <TextField label="Nombre de este dispositivo" description={NAME_HELP} value={p.name} onChange={(e) => p.setName(e.target.value)} />
          </PanelSectionRow>
          {p.nameError && <PanelSectionRow>{p.nameError}</PanelSectionRow>}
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
              <div style={{ fontSize: "3em", fontWeight: "bold", letterSpacing: "0.15em" }}>{state.code}</div>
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
