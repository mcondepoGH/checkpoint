// Monta SOLO el panel (src/Content.tsx). Nunca src/index.tsx: arranca vigilancias con `SteamClient`, que aquí no existe.
import { createRoot } from "react-dom/client";
import { Content } from "../../src/Content";
import { setEstado } from "./fakes/decky-api";
import { estadoDe } from "./states";

setEstado(estadoDe(location.search));
createRoot(document.getElementById("root")!).render(<Content />);
