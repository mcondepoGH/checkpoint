// Situaciones del banco de pruebas: `?estado=<nombre>` (por defecto `vinculado`).
import { ESTADOS } from "./fakes/backend";
import type { Estado } from "./fakes/backend";

export { ESTADOS };
export type { Estado };
export const DEFECTO: Estado = "vinculado";

export function estadoDe(search: string): Estado {
  const e = new URLSearchParams(search).get("estado");
  return (ESTADOS as readonly string[]).includes(e ?? "") ? (e as Estado) : DEFECTO;
}
