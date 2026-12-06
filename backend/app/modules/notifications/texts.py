"""Plantillas es/en del mensaje de los avisos push (el backend no usa el catálogo de la UI: el texto sale ya
traducido al idioma del hub, `settings.default_lang()`; el `code` crudo de un fallo va entre paréntesis para quien lo busque; la recuperación no lo lleva)."""

from typing import List, Optional, Tuple

RESULT_WORD = {
    "es": {"error": "error", "conflict": "conflicto", "aborted": "cancelada", "partial": "parcial"},
    "en": {"error": "error", "conflict": "conflict", "aborted": "aborted", "partial": "partial"},
}
RECOVERY = {"es": "vuelve a sincronizar", "en": "syncs again"}
MANY = {"es": "{n} juegos con cambios de estado", "en": "{n} games changed state"}
TEST = {
    "es": ("Aviso de prueba", "Si ves esto, las notificaciones funcionan."),
    "en": ("Test notification", "If you see this, notifications work."),
}


def _lang(lang: Optional[str]) -> str:
    return lang if lang in RESULT_WORD else "en"


def _what(change: dict, lang: str) -> str:
    ev = change["event"]
    return RECOVERY[lang] if ev == "recovery" else RESULT_WORD[lang].get(ev, ev)


def _game(c: dict) -> str:
    return f"{c['game']} ({c['device']})" if c.get("device") else c["game"]


def render(changes: List[dict], lang: Optional[str]) -> Tuple[str, str]:
    """(título, mensaje) de uno o varios cambios de estado `{game, event, code, params}`."""
    lang = _lang(lang)
    lines = []
    for c in changes:
        line = f"{_game(c)}: {_what(c, lang)}"
        if c.get("code") and c["event"] != "recovery":
            line += f" ({c['code']})"
        lines.append(line)
    if len(changes) == 1:
        return f"{_game(changes[0])}: {_what(changes[0], lang)}", lines[0]
    return MANY[lang].format(n=len(changes)), "\n".join(lines)


def test_message(lang: Optional[str]) -> Tuple[str, str]:
    return TEST[_lang(lang)]
