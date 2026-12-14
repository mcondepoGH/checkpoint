"""installer.iss no se puede compilar en Linux: aquí solo se comprueba lo estático (paridad es/en del asistente y
que cada {cm:...} / CustomMessage('...') tiene texto en los dos idiomas)."""

import re
from pathlib import Path

ISS = (Path(__file__).resolve().parents[2] / "packaging" / "windows" / "installer.iss").read_text(encoding="utf-8")


def _section(name):
    m = re.search(rf"^\[{name}\]\n(.*?)(?=^\[|\Z)", ISS, re.S | re.M)
    return m.group(1) if m else ""


def _keys(section, lang):
    return {m.group(1) for m in re.finditer(rf"^{lang}\.(\w+)=", section, re.M)}


def test_custom_messages_paridad_es_en():
    cm = _section("CustomMessages")
    es, en = _keys(cm, "spanish"), _keys(cm, "english")
    assert es and es == en


def test_messages_paridad_es_en():
    m = _section("Messages")
    assert _keys(m, "spanish") == _keys(m, "english") != set()


def test_todo_custom_message_usado_esta_definido():
    defined = _keys(_section("CustomMessages"), "spanish")
    used = set(re.findall(r"CustomMessage\('(\w+)'\)", ISS)) | set(re.findall(r"\{cm:(\w+)\}", ISS))
    assert used <= defined, used - defined


def test_instalacion_por_usuario_y_parametros_silenciosos():
    assert "PrivilegesRequired=lowest" in ISS
    for p in ("NOLOGIN", "CPUSER", "CPPASSWORD"):
        assert p in ISS


def test_contrasena_limitada_a_72():
    assert ISS.count("MaxLength := 72") == 2


def test_nombre_del_instalador_coincide_entre_iss_build_release_y_selfupdate():
    """El nombre del asset lo fija installer.iss y lo esperan build.ps1, release.yml y la actualización con un clic."""
    from app.core import updates

    root = Path(__file__).resolve().parents[2]
    prefix = updates.INSTALLER_NAME.format(version="{#AppVersion}").replace(".exe", "")
    assert f"OutputBaseFilename={prefix}" in ISS
    stem = updates.INSTALLER_NAME.replace("{version}", "$version")
    assert stem in (root / "packaging/windows/build.ps1").read_text(encoding="utf-8")
    release = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert stem in release and '"packaging/windows/Output/$name.sha256"' in release
    assert "-Tag $env:TAG" in release  # verifica VERSION contra el tag


def test_ci_construye_y_prueba_el_instalador():
    root = Path(__file__).resolve().parents[2]
    ci = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "windows-installer:" in ci and "smoke.ps1" in ci
    smoke = (root / "packaging/windows/smoke.ps1").read_text(encoding="utf-8")
    assert "127.0.0.1:8088" in smoke and "/NOLOGIN=1" in smoke


def test_ci_congela_y_prueba_el_cliente_en_windows():
    root = Path(__file__).resolve().parents[2]
    ci = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    m = re.search(r"^  client-windows:\n(.*?)(?=^  \w[\w-]*:\n)", ci, re.S | re.M)
    assert m
    job = m.group(1)
    assert "runs-on: windows-latest" in job
    assert "checkpoint-client.spec" in job and "smoke-client.ps1" in job
    assert "packaging/windows/requirements.txt" in job
    smoke = (root / "packaging/windows/smoke-client.ps1").read_text(encoding="utf-8")
    assert "version" in smoke and "status" in smoke and "Traceback" in smoke


def _new_password():
    m = re.search(r"^function NewPassword: String;\n(.*?)^end;", ISS, re.S | re.M)
    assert m
    return m.group(1)


def test_generacion_de_contrasena_sin_plan_b_debil():
    body = _new_password()
    assert "Random(" not in body and "Randomize" not in body
    assert "GetInt32" not in body  # no existe en Windows PowerShell 5.1
    assert "RandomNumberGenerator]::Create()" in body and "GetBytes" in body
    assert "Result := ''" in body  # fallo o longitud inválida: cadena vacía


def test_fallo_de_generacion_avisa_y_exige_minimo():
    cm = _section("CustomMessages")
    for lang in ("spanish", "english"):
        assert f"{lang}.PwGenFailed=" in cm and f"{lang}.PasswordShort=" in cm
    assert "CustomMessage('PwGenFailed')" in ISS and "CustomMessage('PasswordShort')" in ISS
    assert "Length(PassEdit.Text) < 8" in ISS


def _spec():
    return (Path(__file__).resolve().parents[2] / "packaging/windows/checkpoint.spec").read_text(encoding="utf-8")


def test_spec_no_depende_de_collect_submodules_app():
    """collect_submodules('app') se evalúa al cargar el spec, cuando backend/ aún no está en sys.path: devolvía []
    y el bundle salía sin el paquete `app`. Se recorren los ficheros de backend/app, sin importar nada."""
    spec = _spec()
    assert 'collect_submodules("app")' not in spec and "collect_submodules('app')" not in spec
    assert '"backend", "app"' in spec and "os.walk" in spec
    assert "hiddenimports=hidden" in spec
    for mod in ("fastapi", "starlette", "uvicorn"):
        assert f'"{mod}"' in spec


def test_spec_comprueba_que_el_paquete_app_no_sale_vacio():
    spec = _spec()
    assert "app.main" in spec and "sys.exit" in spec


def test_modulos_descubiertos_por_el_spec_incluyen_main_y_routers():
    """Misma lógica que el spec, replicada: si cambia la estructura de backend/app hay que mirar el spec."""
    import os

    base = Path(__file__).resolve().parents[1]
    mods = set()
    for dirpath, _dirs, files in os.walk(base / "app"):
        rel = Path(dirpath).relative_to(base)
        for f in files:
            if f.endswith(".py"):
                mods.add(".".join(rel.parts if f == "__init__.py" else (*rel.parts, f[:-3])))
    assert {"app.main", "app.cli", "app.core.settings"} <= mods


def test_smoke_vuelca_log_y_salida_y_falla_rapido_si_el_hub_muere():
    smoke = (Path(__file__).resolve().parents[2] / "packaging/windows/smoke.ps1").read_text(encoding="utf-8")
    assert "HasExited" in smoke
    assert "checkpoint.log" in smoke and "stdout" in smoke and "stderr" in smoke
    assert "finally" in smoke and smoke.index("Show-Diagnostics") < smoke.index("finally")


def test_cli_serve_importa_app_estaticamente():
    cli = (Path(__file__).resolve().parents[1] / "app/cli.py").read_text(encoding="utf-8")
    assert "from .main import app_factory" in cli and '"app.main:app_factory"' not in cli.split("def serve")[1]


# --- Icono propio: .ico multitamaño versionado, usado por el .exe, el instalador, los accesos y «Aplicaciones instaladas» ---
PKG = Path(__file__).resolve().parents[2] / "packaging" / "windows"
SPEC = (PKG / "checkpoint.spec").read_text(encoding="utf-8")


def test_ico_versionado_con_todos_los_tamanos():
    data = (PKG / "assets" / "checkpoint.ico").read_bytes()
    assert data[:4] == b"\x00\x00\x01\x00"  # cabecera ICO
    count = int.from_bytes(data[4:6], "little")
    sizes = {(data[6 + 16 * i] or 256) for i in range(count)}  # ancho 0 = 256
    assert sizes == {16, 24, 32, 48, 64, 128, 256}


def test_make_icon_es_reproducible_y_apunta_al_logo_del_repo():
    src = (PKG / "make_icon.py").read_text(encoding="utf-8")
    assert "icon-512.png" in src and "assets" in src and "checkpoint.ico" in src
    assert (PKG.parents[1] / "frontend" / "public" / "icon-512.png").is_file()


def test_spec_usa_el_ico_obligatorio_en_el_exe_y_lo_empaqueta_para_la_bandeja():
    assert re.search(r'ICON\s*=\s*os\.path\.join\(SPECPATH,\s*"assets",\s*"checkpoint\.ico"\)', SPEC)
    assert "icon=ICON," in SPEC
    assert "else None" not in SPEC  # ya no hay icono opcional: sin .ico el build falla
    assert re.search(r'\(ICON,\s*"assets"\)', SPEC)
    assert re.search(r"for required in \(.*VERSION, ICON\):", SPEC)


def test_instalador_y_accesos_usan_el_icono_de_checkpoint():
    setup = _section("Setup")
    assert re.search(r"^SetupIconFile=assets\\checkpoint\.ico$", setup, re.M)
    assert re.search(r"^UninstallDisplayIcon=\{app\}\\checkpoint\.exe$", setup, re.M)
    icons = _section("Icons")
    lines = [ln for ln in icons.splitlines() if ln.startswith("Name:")]
    assert lines and all("IconFilename:" in ln for ln in lines)
    assert all(re.search(r'IconFilename: "\{app\}\\checkpoint\.exe"', ln) for ln in lines)


# --- Modo «Solo cliente»: un solo instalador con dos modos (hub completo / solo cliente) ---
CLIENT_KEYS = (
    "ModeTitle", "ModeText", "ModeHub", "ModeClient", "HubUrlTitle", "HubUrlText", "HubUrlLabel", "NeedHubUrl",
    "BadHubUrl", "LinkNow", "LinkHint", "ClientFinished", "LinkFailed", "DeleteClientData",
)  # fmt: skip


def test_textos_del_modo_cliente_en_los_dos_idiomas():
    cm = _section("CustomMessages")
    for key in CLIENT_KEYS:
        assert _keys(cm, "spanish") >= {key} and _keys(cm, "english") >= {key}, key
    assert "spanish.ModeTitle=Tipo de instalación" in cm and "english.ModeTitle=Installation type" in cm
    assert "english.ClientFinished=The Checkpoint client is installed and will start when you sign in." in cm


def test_el_hub_completo_no_incluye_el_cliente_y_el_cliente_no_incluye_el_hub():
    files = [ln for ln in _section("Files").splitlines() if ln.startswith("Source:")]
    hub = [ln for ln in files if r"dist\checkpoint\*" in ln]
    client = [ln for ln in files if r"dist\checkpoint-client\*" in ln]
    assert len(hub) == 1 and "Check: not ClientMode" in hub[0]
    assert len(client) == 1 and "Check: ClientMode" in client[0] and "not ClientMode" not in client[0]


def test_silencioso_siempre_es_hub_completo_sin_preguntas():
    m = re.search(r"^function ClientMode: Boolean;\n(.*?)^end;", ISS, re.S | re.M)
    assert m and "WizardSilent" in m.group(1)
    skip = re.search(r"^function ShouldSkipPage.*?^end;", ISS, re.S | re.M).group(0)
    for page in ("ModePage", "HubUrlPage", "AccessPage"):
        assert page in skip
    assert "ClientMode" in skip and "WizardSilent" in skip


def test_el_hub_en_modo_cliente_no_se_instala_ni_se_escribe_env():
    run = _section("Run")
    for ln in run.splitlines():
        if "checkpoint.exe" in ln and "checkpoint-client.exe" not in ln:
            assert "not ClientMode" in ln or "WizardSilent" in ln, ln
    step = re.search(r"^procedure CurStepChanged.*?^end;", ISS, re.S | re.M).group(0)
    assert "ClientMode" in step and "LinkClient" in step


def test_url_del_hub_validada_y_sin_shell():
    assert "function ValidHubUrl" in ISS
    body = re.search(r"^function ValidHubUrl.*?^end;", ISS, re.S | re.M).group(0)
    assert "http://" in body and "https://" in body
    assert "'\"'" in body and "' '" in body  # rechaza comillas y espacios
    link = re.search(r"^function LinkClient.*?^end;", ISS, re.S | re.M).group(0)
    assert "ValidHubUrl" in link and "{cmd}" not in link and "powershell" not in link.lower()
    assert "checkpoint-client.exe" in link and "'link" in link and "ewWaitUntilTerminated" in link
    assert "'install'" in link


def test_el_desinstalador_quita_la_tarea_y_el_proceso_del_cliente():
    from_pkg = _section("UninstallRun")
    assert "/Delete /TN Checkpoint /F" in from_pkg and "/IM checkpoint.exe /F" in from_pkg
    assert "/Delete /TN Checkpoint-Client /F" in from_pkg and "/IM checkpoint-client.exe /F" in from_pkg
    ids = re.findall(r'RunOnceId: "(\w+)"', from_pkg)
    assert len(ids) == len(set(ids)) == 4


def test_nombre_de_la_tarea_del_cliente_coincide_con_windows_task():
    src = (PKG.parents[1] / "checkpoint-client/src/checkpoint_client/windows_task.py").read_text(encoding="utf-8")
    name = re.search(r'^TASK_NAME = "([^"]+)"', src, re.M).group(1)
    assert f"/Delete /TN {name} /F" in _section("UninstallRun")


def test_build_construye_el_cliente_antes_del_instalador():
    build = (PKG / "build.ps1").read_text(encoding="utf-8")
    assert "checkpoint-client.spec" in build and "pip install" in build and "checkpoint-client" in build
    assert "dist/checkpoint-client/checkpoint-client.exe" in build
    assert build.index("checkpoint-client.spec") < build.index("& $iscc")


def test_si_link_falla_avisa_no_instala_y_deja_el_texto_final_por_defecto():
    link = re.search(r"^function LinkClient.*?^end;", ISS, re.S | re.M).group(0)
    assert "LinkCheck.Checked" in link and "CustomMessage('LinkFailed')" in link
    assert link.index("CustomMessage('LinkFailed')") < link.index("'install'")  # install solo tras un link correcto
    assert "ClientReady := LinkClient" in ISS
    page = re.search(r"^procedure CurPageChanged.*?^end;", ISS, re.S | re.M).group(0)
    assert "ClientReady" in page and "ClientFinished" in page


def test_desinstalador_desvincula_y_pregunta_por_los_datos_de_cada_modo():
    body = re.search(r"^procedure CurUninstallStepChanged.*?^end;", ISS, re.S | re.M).group(0)
    assert "usUninstall" in body and "'unlink'" in body and "SW_HIDE" in body
    assert body.index("usUninstall") < body.index("usPostUninstall")  # se mira y desvincula antes de borrar ficheros
    assert body.count("UninstallSilent()") == 1 and body.count("MB_DEFBUTTON2") == 2
    assert re.search(r"if HubInstalled then\s+if MsgBox\(CustomMessage\('DeleteData'\)", body)
    assert re.search(r"if ClientInstalled then\s+if MsgBox\(CustomMessage\('DeleteClientData'\)", body)
    assert r"{%USERPROFILE}\.config\checkpoint-client" in body


def test_ruta_de_config_del_cliente_en_windows_coincide_con_el_texto():
    cm = _section("CustomMessages")
    assert r"%USERPROFILE%\.config\checkpoint-client" in cm


def _proc(name):
    m = re.search(rf"^(?:procedure|function) {name}\b.*?^end;", ISS, re.S | re.M)
    assert m, name
    return m.group(0)


def test_el_cliente_se_anade_al_path_del_usuario_y_nunca_al_del_sistema():
    assert "ChangesEnvironment=yes" in _section("Setup")
    add = _proc("AddToUserPath")
    assert "HKCU" in add and "'Environment'" in add and "'Path'" in add
    assert "RegWriteExpandStringValue" in add and "RegQueryStringValue" in add  # REG_EXPAND_SZ, sin expandir lo que hay
    assert "PathHasDir" in add  # idempotente
    assert "HKLM" not in ISS and "HKEY_LOCAL_MACHINE" not in ISS and "HKA" not in ISS
    step = _proc("CurStepChanged")
    client = step[step.index("ClientMode()") :]
    assert client.index("AddToUserPath(ExpandConstant('{app}'))") < client.index("LinkClient")


def test_la_comparacion_del_path_es_entrada_a_entrada_sin_mayusculas_ni_barra_final():
    eq = _proc("PathEntryEquals")
    assert "CompareText" in eq and "RemoveBackslashUnlessRoot" in eq
    assert "';'" in _proc("PathHasDir") and "PathEntryEquals" in _proc("PathHasDir")


def test_el_desinstalador_quita_solo_la_entrada_del_cliente_del_path():
    rm = _proc("RemoveFromUserPath")
    assert "HKCU" in rm and "'Environment'" in rm and "'Path'" in rm and "RegWriteExpandStringValue" in rm
    assert "PathEntryEquals" in rm and "RegDeleteValue" not in rm  # si queda vacío, el valor se deja vacío
    body = _proc("CurUninstallStepChanged")
    assert re.search(r"if ClientInstalled then\s+RemoveFromUserPath\(ExpandConstant\('\{app\}'\)\)", body)
    assert body.index("usUninstall") < body.index("RemoveFromUserPath") < body.index("usPostUninstall")


def test_aviso_de_consola_nueva_en_los_dos_idiomas():
    cm = _section("CustomMessages")
    assert "spanish.ClientPathNote=" in cm and "english.ClientPathNote=" in cm
    assert "NUEVA" in cm and "NEW" in cm
    page = _proc("CurPageChanged")
    assert "ClientPathNote" in page and "ClientMode()" in page


def test_texto_final_propio_del_modo_cliente_sin_vincular():
    cm = _section("CustomMessages")
    assert (
        "spanish.ClientFinishedNotLinked=El cliente de Checkpoint está instalado. "
        "Para vincular este equipo con el hub, ejecuta «checkpoint-client link <URL del hub>»."
    ) in cm
    assert (
        "english.ClientFinishedNotLinked=The Checkpoint client is installed. "
        "To link this computer to the hub, run “checkpoint-client link <hub URL>”."
    ) in cm
    page = _proc("CurPageChanged")
    assert re.search(r"if ClientReady then[^;]*'ClientFinished'\)\s*else[^;]*'ClientFinishedNotLinked'\)", page, re.S)


def test_la_url_del_hub_se_comprueba_contra_el_hub_antes_de_avanzar():
    reach = _proc("HubReachable")
    assert "WinHttp.WinHttpRequest.5.1" in reach and "CreateOleObject" in reach
    assert "/api/session" in reach and "noLogin" in reach and "Status = 200" in reach
    assert "SetTimeouts" in reach and "Variant" in reach
    assert re.search(r"\btry\b.*\bexcept\b.*\bend;", reach, re.S)
    assert ISS.index("function HubReachable") < ISS.index("function NextButtonClick")
    nxt = _proc("NextButtonClick")
    hub = nxt[nxt.index("HubUrlPage.ID") : nxt.index("AccessPage.ID")]
    assert hub.index("ValidHubUrl") < hub.index("HubReachable")
    assert re.search(r"not HubReachable\(.*?MB_YESNO or MB_DEFBUTTON2\) = IDNO", hub, re.S)
    assert "HubUnreachable" in hub and "Result := False" in hub


def test_aviso_de_hub_no_encontrado_en_los_dos_idiomas():
    cm = _section("CustomMessages")
    assert "spanish.HubUnreachable=No se encontró un hub de Checkpoint en %1." in cm
    assert "english.HubUnreachable=No Checkpoint hub was found at %1." in cm
    assert "FmtMessage(CustomMessage('HubUnreachable')" in _proc("NextButtonClick")


def test_silencioso_con_clientonly_instala_solo_el_cliente():
    """`/MODE=client` (sin mayúsculas) en silencioso elige «Solo cliente»; sin él, el silencioso sigue siendo Hub completo."""
    m = re.search(r"^function ClientMode: Boolean;\n(.*?)^end;", ISS, re.S | re.M)
    assert m
    body = m.group(1)
    assert "WizardSilent()" in body and "{param:MODE|}" in body and "ModePage.SelectedValueIndex" in body
    # El hub silencioso (arranque tras instalar) solo si NO es modo cliente.
    silent_run = [ln for ln in _section("Run").splitlines() if "Check: WizardSilent" in ln or "WizardSilent and" in ln]
    assert silent_run and all("not ClientMode" in ln for ln in silent_run)


def test_silencioso_cliente_no_vincula_ni_toca_config_ni_pregunta():
    step = re.search(r"^procedure CurStepChanged.*?^end;", ISS, re.S | re.M).group(0)
    client_branch = step.split("if ClientMode() then", 1)[1].split("Exit;", 1)[0]
    assert "AddToUserPath" in client_branch
    # LinkClient (link + install) solo con asistente: en silencioso la vinculación y el arranque ya existen y no se tocan.
    assert (
        "if WizardSilent() then RestartClientTask" in client_branch
        and "else ClientReady := LinkClient" in client_branch
    )
    # Ninguna escritura de .env del hub ni de config del cliente en el modo cliente.
    assert "WriteEnv" not in client_branch and "config" not in client_branch.lower()
    # Sin ventanas bloqueantes en silencioso: el único MsgBox del flujo de instalación está en LinkClient (solo con asistente)
    # y en NextButtonClick/GenerateClick (páginas que se saltan).
    link = re.search(r"^function LinkClient: Boolean;.*?^end;", ISS, re.S | re.M).group(0)
    assert "MsgBox" in link
    assert "WizardSilent" not in link  # la guarda está en el llamador


def test_ci_instala_el_cliente_en_silencio_y_comprueba_que_responde():
    root = Path(__file__).resolve().parents[2]
    ci = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    m = re.search(r"^  windows-installer:\n(.*?)(?=^  \w[\w-]*:\n)", ci, re.S | re.M)
    assert m and "smoke-client-installer.ps1" in m.group(1)
    smoke = (root / "packaging/windows/smoke-client-installer.ps1").read_text(encoding="utf-8")
    for needle in ("/VERYSILENT", "/MODE=client", "/SUPPRESSMSGBOXES", "ExitCode", "checkpoint-client.exe", "version"):
        assert needle in smoke, needle
    # Reinstalación encima: la config y la vinculación (sentinelas) se conservan.
    assert "CHECKPOINT_CLIENT_CONFIG_DIR" not in smoke or "Remove-Item Env:" in smoke
    assert "no debe" in smoke or "conserv" in smoke


def test_silencioso_cliente_para_el_vigilante_antes_de_copiar_y_lo_relanza_si_existe():
    step = re.search(r"^procedure CurStepChanged.*?^end;", ISS, re.S | re.M).group(0)
    assert "ssInstall" in step and "StopClientSilently" in step
    stop = re.search(r"^procedure StopClientSilently;.*?^end;", ISS, re.S | re.M).group(0)
    assert "/End /TN Checkpoint-Client" in stop and "/IM checkpoint-client.exe /F" in stop
    assert "SW_HIDE" in stop and "MsgBox" not in stop
    restart = re.search(r"^procedure RestartClientTask;.*?^end;", ISS, re.S | re.M).group(0)
    assert "/Query /TN Checkpoint-Client" in restart and "(rc = 0)" in restart
    assert "/Run /TN Checkpoint-Client" in restart and "/Create" not in restart
    assert "RestartClientTask" in step


def test_modo_param_no_distingue_mayusculas_y_sin_parametro_el_silencioso_es_hub():
    assert "CompareText(ExpandConstant('{param:MODE|}'), 'client') = 0" in ISS
    assert "Check: WizardSilent and not ClientMode" in ISS  # el hub se relanza solo si no es modo cliente


def test_el_path_del_cliente_no_se_duplica_al_reinstalar():
    add = re.search(r"^procedure AddToUserPath.*?^end;", ISS, re.S | re.M).group(0)
    assert "PathHasDir(cur, dir) then Exit" in add


def test_spec_empaqueta_checkpoint_core_en_el_hub():
    spec = (Path(__file__).resolve().parents[2] / "packaging/windows/checkpoint.spec").read_text(encoding="utf-8")
    assert '"checkpoint-core", "src"' in spec and 'collect_submodules("checkpoint_core")' in spec


def test_link_client_pasa_no_install_y_pause_on_error():
    link = re.search(r"^function LinkClient.*?^end;", ISS, re.S | re.M).group(0)
    assert (
        "--no-install" in link and "--pause-on-error" in link
    )  # el motivo del fallo se ve y no pregunta por el arranque
