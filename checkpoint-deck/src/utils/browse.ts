import { FileSelectionType, openFilePicker } from "@decky/api";
import { pickerStart } from "../api/callables";
import { capture } from "../events/capture";
import { pickerArgs } from "../texts";

/** Selector nativo de Decky sobre una carpeta: valida antes la ruta inicial (`picker_start`) y devuelve la carpeta elegida, o null si
 *  se cancela o falla (el fallo conocido de Decky lo avisa `pickerListeners`). `onBusy` marca la espera de `picker_start`. El panel
 *  puede estar desmontado cuando resuelve: quien llama no debe depender de `setState` de su componente. */
export async function browseFolder(want: string, onBusy: (b: boolean) => void): Promise<string | null> {
  let start = "/";
  onBusy(true);
  try {
    const r = await pickerStart(want);
    if (r.ok && typeof r.path === "string" && r.path.startsWith("/")) start = r.path;
  } catch (e) {
    capture("ruta inicial del selector")(e);
  } finally {
    onBusy(false);
  }
  try {
    const picked = await openFilePicker(FileSelectionType.FOLDER, ...pickerArgs(start));
    return picked?.path ? picked.path : null;
  } catch (e) {
    if (e !== "User canceled") capture("selector de carpetas")(e); // cancelar rechaza con ese texto: no es un fallo
    return null;
  }
}
