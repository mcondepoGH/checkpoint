import { ackVersion, checkUpdate, getState } from "../api/callables";
import { showToast } from "../components/ui";
import { UPDATED_TOAST, UpdateInfo, VER_AUTO_TOAST } from "../texts";
import { VersionNotifier, hasUpdate, updatedTo } from "../utils/panel";
import { setShared } from "./shared";

const versionNotifier = new VersionNotifier();

// ---- versión: aviso automático y «Checkpoint actualizado a X» ----
export function applyUpdate(u: UpdateInfo, auto: boolean): void {
  setShared({ update: u, ...(u.compat ? { compat: u.compat } : {}) });
  if (auto && hasUpdate(u) && versionNotifier.shouldToast(u.latest)) showToast("info", VER_AUTO_TOAST(u.latest ?? "?"));
}
export async function autoCheckUpdate(): Promise<void> {
  const s = await getState();
  if (s.status !== "linked") return;
  applyUpdate(await checkUpdate(), true);
}
export async function announceVersion(): Promise<void> {
  const r = await ackVersion();
  setShared({ version: r.current ?? null });
  const to = updatedTo(r.previous, r.current);
  if (to) showToast("ok", UPDATED_TOAST(to));
}
