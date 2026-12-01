import { ButtonItem, PanelSection, PanelSectionRow } from "@decky/ui";
import { useCrashes } from "../events/capture";
import { LongText } from "./ui";

export function CrashNotices() {
  const [items, dismiss] = useCrashes();
  if (items.length === 0) return null;
  return (
    <PanelSection title="Fallos detectados">
      {items.map((it) => (
        <div key={it.id}>
          <PanelSectionRow>
            <LongText label={it.title}>
              <b>{it.title}</b>
              {it.details ? `\n${it.details}` : ""}
            </LongText>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem layout="below" onClick={() => dismiss(it.id)}>
              Descartar
            </ButtonItem>
          </PanelSectionRow>
        </div>
      ))}
    </PanelSection>
  );
}
