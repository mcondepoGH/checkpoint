import { State, SyncState } from "../api/types";
import { Shared } from "../state/shared";
import { TabId } from "../texts";
import { SyncGate } from "../utils/panel";

export interface Ctx {
  state: State;
  sync: SyncState;
  setSync: (s: SyncState) => void;
  sh: Shared;
  playing: string | null;
  outdated: boolean;
  online: boolean;
  gate: SyncGate;
  preparing: boolean;
  setTab: (t: TabId) => void;
  syncAllClick: () => void;
  syncRestClick: () => void;
  cancel: () => void;
  run: (f: () => Promise<SyncState>) => () => void;
  names: Record<string, string>;
}
