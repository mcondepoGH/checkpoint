"""Plantillas es/en del mensaje legible de los avisos (el backend no usa el catálogo de la UI: el texto sale ya
traducido al idioma del hub, `settings.default_lang()`; el `code` crudo de un fallo va entre paréntesis para quien lo busque; la recuperación no lo lleva)."""

from typing import List, Optional, Tuple

RESULT_WORD = {
    "es": {"error": "error", "conflict": "conflicto", "aborted": "cancelada", "partial": "parcial"},
    "en": {"error": "error", "conflict": "conflict", "aborted": "aborted", "partial": "partial"},
}
RECOVERY = {"es": "vuelve a sincronizar", "en": "syncs again"}
MANY = {"es": "Checkpoint: {n} juegos con cambios de estado", "en": "Checkpoint: {n} games changed state"}
TEST = {
    "es": ("Checkpoint: aviso de prueba", "Aviso de prueba de Checkpoint."),
    "en": ("Checkpoint: test alert", "Checkpoint test alert."),
}


def _lang(lang: Optional[str]) -> str:
    return lang if lang in RESULT_WORD else "en"


def _what(change: dict, lang: str) -> str:
    ev = change["event"]
    return RECOVERY[lang] if ev == "recovery" else RESULT_WORD[lang].get(ev, ev)


def render(changes: List[dict], lang: Optional[str]) -> Tuple[str, str]:
    """(título, mensaje) de uno o varios cambios de estado `{game, event, code, params}`."""
    lang = _lang(lang)
    lines = []
    for c in changes:
        line = f"{c['game']}: {_what(c, lang)}"
        if c.get("code") and c["event"] != "recovery":
            line += f" ({c['code']})"
        lines.append(line)
    if len(changes) == 1:
        return f"Checkpoint: {changes[0]['game']} {_what(changes[0], lang)}", lines[0]
    return MANY[lang].format(n=len(changes)), "\n".join(lines)


def test_message(lang: Optional[str]) -> Tuple[str, str]:
    return TEST[_lang(lang)]
