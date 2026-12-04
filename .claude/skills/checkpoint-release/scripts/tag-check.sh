#!/usr/bin/env bash
# Valida un tag de Checkpoint antes de `git tag`: formato vX.Y.Z o vX.Y.Z-rc.N y que la versión (sin `v`) coincida con
# la declarada en VERSION, frontend/package.json y frontend/package-lock.json (raíz y packages[""]).
# Uso: tag-check.sh <tag>   (desde cualquier carpeta del repo). Exit 0 si todo cuadra; 1 si no; 2 por mal uso.
set -u

tag="${1:-}"
if [ -z "$tag" ]; then
  echo "Uso: tag-check.sh <tag>  (p. ej. v2.10.2 o v2.11.0-rc.1)" >&2
  exit 2
fi

if ! [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?$ ]]; then
  echo "Tag inválido: '$tag'. Formato esperado: vX.Y.Z o vX.Y.Z-rc.N" >&2
  exit 1
fi
version="${tag#v}"

raiz="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "No estás en un repositorio git." >&2; exit 2; }

fallos=0
comprueba() { # <fichero> <versión declarada>
  if [ "$2" != "$version" ]; then
    echo "Versión desincronizada: $1 declara '${2:-<vacío>}' y el tag pide '$version'." >&2
    fallos=1
  fi
}

[ -f "$raiz/VERSION" ] || { echo "Falta VERSION." >&2; exit 1; }
comprueba VERSION "$(tr -d '[:space:]' < "$raiz/VERSION")"

leer_json() { # <fichero> <expresión JS sobre j>
  node -e 'const j=JSON.parse(require("fs").readFileSync(process.argv[1],"utf8"));process.stdout.write(String(eval(process.argv[2])??""))' "$1" "$2" 2>/dev/null
}
comprueba frontend/package.json "$(leer_json "$raiz/frontend/package.json" 'j.version')"
comprueba frontend/package-lock.json "$(leer_json "$raiz/frontend/package-lock.json" 'j.version')"
comprueba 'frontend/package-lock.json (packages[""])' "$(leer_json "$raiz/frontend/package-lock.json" 'j.packages[""].version')"

if [ "$fallos" -ne 0 ]; then
  echo "No etiquetes $tag hasta sincronizar las versiones (commit de versión de checkpoint-release)." >&2
  exit 1
fi
echo "OK: $tag coincide con VERSION, frontend/package.json y frontend/package-lock.json."
