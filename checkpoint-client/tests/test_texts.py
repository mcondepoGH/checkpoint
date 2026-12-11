"""Los textos aprobados de la tarjeta, tal cual (y nada de literales sueltos en `cli.py`)."""

import string
from pathlib import Path

from checkpoint_client import texts


def test_approved_texts_are_verbatim():
    assert (
        texts.HELP_ROOT == "checkpoint-client: sincroniza los guardados de tus juegos con el hub de Checkpoint, sin SSH"
    )
    assert texts.WATCH_NO_PROCESS.format(game="G") == (
        "G no tiene proceso ni appid de Steam en el hub, ni ruta en este equipo: no se puede vigilar."
    )
    assert texts.LINK_WAITING == "Esperando aceptación en el hub… (Ctrl+C para cancelar)"
    assert texts.LINK_CODE.format(code="123 456") == (
        "Código de vinculación: 123 456. Acéptalo en el hub (Configuración > Biblioteca > Solicitudes de vinculación). "
        "Caduca en 10 minutos."
    )
    assert texts.SYNC_DOWNLOADED.format(game="Hades", n=3, path="/x/Hades") == (
        "Hades: bajado (3 ficheros). Tu carpeta anterior quedó en «/x/Hades.checkpoint-backup»."
    )
    assert texts.SYNC_SUMMARY.format(ok=2, c=1, e=0) == "2 al día o sincronizados, 1 en conflicto, 0 con error."
    assert texts.ERR_NOT_LINKED == "Este equipo no está vinculado. Ejecuta «checkpoint-client link <hub>»."
    assert texts.ERR_RATE_LIMITED.format(s=5) == "El hub pide esperar antes de otra petición. Espera 5 s."
    assert (
        texts.SYNC_RUNNING.format(game="Hades")
        == "Hades está abierto: no se sincroniza. Ciérralo y vuelve a intentarlo."
    )


def test_watcher_texts_approved_by_the_user():
    assert texts.WATCH_RUNNING == "Ya hay un vigilante en marcha."
    assert texts.STATUS_KEYS["watch"] == "vigilante"
    assert (texts.STATUS_WATCH_ACTIVE, texts.STATUS_WATCH_STOPPED) == ("activo", "parado")
    assert texts.SYNC_RUNNING_WATCHED.format(game="Hades") == (
        "Hades está abierto: no se sincroniza. El vigilante lo sincronizará al cerrarlo."
    )


def test_uninstall_texts_approved_by_the_user():
    assert texts.UNINSTALL_DONE_LINUX == "Desinstalado el arranque automático y detenido el vigilante de systemd."
    assert texts.UNINSTALL_FAILED.format(reason="x") == "No se pudo quitar la unidad systemd --user: x."


def test_keyring_locked_text_approved_by_the_user():
    assert texts.KEYRING_LOCKED == (
        "No se pudo leer la clave del llavero (bloqueado o borrada). "
        "Desbloquéalo o ejecuta «checkpoint-client link --force»."
    )


def test_version_texts_approved_in_the_card():
    assert texts.UPDATE_UP_TO_DATE.format(v="1.0.0") == "El cliente está al día (1.0.0)."
    assert texts.UPDATE_AVAILABLE.format(v="1.2.0", c="1.0.0") == "Hay una versión nueva: 1.2.0 (instalada: 1.0.0)."
    assert texts.UPDATE_COMMAND.format(url="https://x/w.whl") == "UV_VENV_CLEAR=1 pipx install --force https://x/w.whl"
    assert texts.UPDATE_FAILED.format(reason="x") == "No se pudo comprobar la versión nueva: x."


def test_engine_error_texts_do_not_mention_deck():
    assert all("Deck" not in t for t in texts.SYNC_ERRORS.values())
    assert texts.SYNC_ERRORS["no_space"].endswith("en este equipo para bajar los ficheros.")


def test_every_format_field_is_filled_by_known_names():
    allowed = {"code", "device", "where", "game", "n", "path", "i", "name", "message", "ok", "c", "e", "url", "min",
              "s", "log", "key", "value", "reason", "v", "command"}  # fmt: skip
    for name in dir(texts):
        value = getattr(texts, name)
        if isinstance(value, str):
            fields = {f for _, f, _, _ in string.Formatter().parse(value) if f}
            assert fields <= allowed, (name, fields - allowed)


def test_help_texts_have_no_final_period_approved_by_the_user():
    helps = {k: v for k, v in vars(texts).items() if k.startswith("HELP_") and isinstance(v, str)}
    assert helps and not [k for k, v in helps.items() if v.endswith(".")]


def test_update_failure_reasons_approved_by_the_user():
    assert texts.UPDATE_REASONS == {
        "network": "no se pudo conectar con GitHub",
        "timeout": "GitHub no respondió a tiempo",
        "rate_limited": "GitHub limitó las consultas, inténtalo más tarde",
        "http": "GitHub respondió con un error",
        "invalid": "la respuesta de GitHub no es válida",
    }


def test_update_texts_approved_by_the_user():
    assert texts.UPDATE_ASK == "¿Actualizar? [s/N] "
    assert texts.UPDATE_CANCELLED == "No se ha cambiado nada."
    assert texts.UPDATE_DONE.format(v="1.2.0") == "Cliente actualizado a la versión 1.2.0."
    assert texts.UPDATE_RESTARTED == "El vigilante se ha reiniciado con la versión nueva."
    assert texts.UPDATE_NOT_PIPX.format(command="X") == (
        "Este cliente no está instalado con pipx, así que no se puede actualizar desde aquí. "
        "No se ha cambiado nada. Actualízalo a mano: X"
    )
    assert texts.UPDATE_NO_SHA256 == (
        "La versión nueva no trae su fichero .sha256, así que no se puede comprobar. No se ha instalado nada."
    )
    assert texts.UPDATE_SHA_MISMATCH == "La descarga no coincide con su SHA-256. No se ha instalado nada."
    assert texts.UPDATE_DOWNLOAD_FAILED.format(reason="r") == (
        "No se pudo descargar la versión nueva: r. No se ha cambiado nada."
    )
    assert texts.UPDATE_PIPX_FAILED.format(reason="r", command="C") == (
        "pipx no pudo instalar la versión nueva: r. Vuelve a intentarlo o actualiza a mano: C"
    )
    assert texts.UPDATE_RESTART_FAILED.format(reason="r") == (
        "El cliente se actualizó, pero no se pudo reiniciar el vigilante: r. "
        "Reinícialo con: systemctl --user restart checkpoint-client.service."
    )
    assert texts.HELP_UPDATE == "actualiza el cliente a la última versión (pide confirmación)"
    assert texts.HELP_UPDATE_YES == "actualiza sin pedir confirmación"
    assert texts.UPDATE_DOWNLOAD_REASONS == {
        "not_https": "la dirección de descarga no es https",
        "too_large": "la descarga es demasiado grande",
        "invalid": "el nombre del fichero descargado no es válido",
    }


def test_update_windows_texts_approved_by_the_user():
    assert texts.UPDATE_NOT_FROZEN == (
        "Este cliente no está instalado con el instalador de Windows, así que no se puede actualizar desde aquí. "
        "No se ha cambiado nada."
    )
    assert texts.UPDATE_NO_SETUP == "No se encuentra el instalador de Windows en la Release. No se ha cambiado nada."
    assert texts.UPDATE_SETUP_LAUNCHED == (
        "Se ha lanzado el instalador de la versión nueva. Termina en segundo plano en unos segundos; "
        "si el vigilante arranca al iniciar sesión, se reinicia solo."
    )
    assert texts.UPDATE_SETUP_LAUNCH_FAILED.format(reason="r") == (
        "No se pudo lanzar el instalador: r. No se ha cambiado nada."
    )


def test_no_text_is_pending_approval():
    source = Path(texts.__file__).read_text(encoding="utf-8")
    assert "PENDIENTE" not in source


def test_update_notice_texts_approved():
    # Aprobados: aviso de versión nueva en `status` y en el registro del vigilante
    assert texts.UPDATE_HINT == "Actualiza con: checkpoint-client update."
    assert texts.UPDATE_NOTICE.format(v="1.2.0", c="1.0.0") == (
        "Hay una versión nueva: 1.2.0 (instalada: 1.0.0). Actualiza con: checkpoint-client update."
    )
