import { useEffect, useRef, useState } from "react";
import { ButtonItem, Field, Focusable, PanelSection, PanelSectionRow } from "@decky/ui";
import { checkUpdate } from "../api/callables";
import { Callout, InfoRow, Note, MUTED, PathRow, SPACE, TYPE, WRAP } from "../components/ui";
import { capture } from "../events/capture";
import { applyUpdate } from "../state/update";
import { COPY_BUTTON, COPY_FAIL, COPY_OK, UPDATE_STEPS, UpdateInfo, VER_AVAILABLE, VER_CHECK, VER_CHECKING, VER_HOW, VER_INSTALLED, VER_NOT_SELF, VER_PLUGIN, VER_TITLE, describeCompat, describeUpdate, pluginUrl } from "../texts";
import { copyText } from "../utils/clipboard";
import { hasUpdate } from "../utils/panel";
import { Ctx } from "./ctx";

// ---- Versión ----
export function VersionTab({ ctx }: { ctx: Ctx }) {
  const { sh } = ctx;
  const [text, setText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState<boolean | null>(null);
  const copyTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (copyTimer.current) clearTimeout(copyTimer.current); }, []);
  const info = sh.update;
  const copy = async (url: string) => {
    const ok = await copyText(url);
    setCopied(ok);
    if (copyTimer.current) clearTimeout(copyTimer.current);
    copyTimer.current = setTimeout(() => setCopied(null), 6000);
  };
  const offer = info?.state === "available" && !info.reason && !!info.hub_url;
  const avail = hasUpdate(info);
  const check = async () => {
    setBusy(true);
    setText(VER_CHECKING);
    try {
      const u = await checkUpdate();
      applyUpdate(u, true);
      setText(describeUpdate(u));
    } catch (e) {
      capture("buscar actualizaciones")(e as Error);
      setText(describeUpdate({ state: "error", error: "unexpected" }));
    } finally {
      setBusy(false);
    }
  };
  return (
    <PanelSection title={VER_TITLE}>
      {avail ? (
        <PanelSectionRow>
          <Focusable style={{ display: "flex", gap: SPACE.lg, alignItems: "center", justifyContent: "center", width: "100%" }}>
            <InfoRow stacked title={VER_INSTALLED} value={info?.current ?? sh.version ?? "?"} />
            <span aria-hidden="true">→</span>
            <InfoRow stacked title={VER_AVAILABLE} value={info?.latest} tone="info" />
          </Focusable>
        </PanelSectionRow>
      ) : (
        <PanelSectionRow>
          <Field label={VER_PLUGIN} focusable>
            {sh.version ?? info?.current ?? "?"}
          </Field>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={busy} onClick={check}>
          {VER_CHECK}
        </ButtonItem>
      </PanelSectionRow>
      {(text ?? (info ? describeUpdate(info) : null)) && (
        <Note kind="status">{text ?? describeUpdate(info as UpdateInfo)}</Note>
      )}
      {ctx.outdated && !avail && (
        <PanelSectionRow>
          <Callout tone="err">{describeCompat("plugin_outdated")}</Callout>
        </PanelSectionRow>
      )}
      {(offer || ctx.outdated) && info?.hub_url && (
        <>
          <PanelSectionRow>
            <div style={{ ...WRAP, ...TYPE.title }}>{VER_HOW}</div>
          </PanelSectionRow>
          <Note kind="info">{UPDATE_STEPS[0]}</Note>
          <Note kind="info">{UPDATE_STEPS[1]}</Note>
          <PanelSectionRow>
            <PathRow path={pluginUrl(info.hub_url)} />
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" description={copied === null ? undefined : copied ? COPY_OK : COPY_FAIL} onClick={() => copy(pluginUrl(info.hub_url!))}>
              {COPY_BUTTON}
            </ButtonItem>
          </PanelSectionRow>
          <Note kind="info">{UPDATE_STEPS[2]}</Note>
          <PanelSectionRow>
            <div style={MUTED}>{VER_NOT_SELF}</div>
          </PanelSectionRow>
        </>
      )}
    </PanelSection>
  );
}
