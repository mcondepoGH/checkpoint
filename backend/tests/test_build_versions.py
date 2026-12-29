"""Versiones y empaquetado reproducibles: una sola fuente de versiones (.python-version, .nvmrc), Dockerfile con digests,
HEALTHCHECK, .dockerignore y el job `docker` de CI. Comprobaciones estáticas sobre ficheros del repo."""

import json
import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _from_tags(image):
    return re.findall(rf"^FROM {image}:(\S+?)(?:@\S+)?(?:\s+AS \S+)?$", _read("Dockerfile"), re.M)


def test_dockerfile_usa_python_y_node_de_los_ficheros_de_version():
    py = _read(".python-version").strip()
    node = _read(".nvmrc").strip()
    tags = _from_tags("python")
    assert tags and all(t.startswith(py + "-") for t in tags), tags
    tags = _from_tags("node")
    assert tags and all(t.startswith(node + "-") for t in tags), tags


def test_workflows_sin_version_literal_de_python_ni_node():
    literal = []
    for wf in WORKFLOWS:
        for n, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
            m = re.match(r"\s*(?:- )?(python|node)-version:\s*(.*?)\s*(#.*)?$", line)
            if not m:
                continue
            value = m.group(2).strip("\"'")
            # única excepción: el mínimo 3.8 del core (el plugin corre en el Python de Decky)
            if value in ("3.8", "${{ matrix.python-version }}", ""):
                continue
            literal.append(f"{wf.name}:{n}: {line.strip()}")
    assert not literal, literal


def test_workflows_usan_los_ficheros_de_version():
    for wf in WORKFLOWS:
        data = yaml.safe_load(wf.read_text(encoding="utf-8"))
        for name, job in data["jobs"].items():
            for step in job.get("steps", []):
                uses = step.get("uses", "")
                for action, key, fichero in (
                    ("actions/setup-python@", "python-version-file", ".python-version"),
                    ("actions/setup-node@", "node-version-file", ".nvmrc"),
                ):
                    if not uses.startswith(action):
                        continue
                    got = step["with"].get(key)
                    where = f"{wf.name}:{name}"
                    # el job `core` recibe el fichero (o vacío para 3.8) de su matriz
                    assert got in (fichero, "${{ matrix.python-version-file }}"), where
    ci = _read(".github/workflows/ci.yml")
    assert "AUDIT_NODE_VERSION" not in _read(".github/workflows/audit.yml")
    assert "AUDIT_PYTHON_VERSION" not in _read(".github/workflows/audit.yml")
    assert "python-version-file: .python-version" in ci


def test_todo_from_del_dockerfile_lleva_digest():
    froms = re.findall(r"^FROM (\S+)", _read("Dockerfile"), re.M)
    assert froms
    for ref in froms:
        assert re.search(r":\S+@sha256:[0-9a-f]{64}$", ref), ref


def test_release_reconstruye_sin_cache_la_etapa_final_con_apk_upgrade():
    # la base va fijada por digest: con caché, BuildKit no reejecuta `apk upgrade` y la imagen sale con CVE ya corregidos
    stages = re.split(r"^(?=FROM )", _read("Dockerfile"), flags=re.M)
    stages = [s for s in stages if s.startswith("FROM ")]
    upgrade = [i for i, s in enumerate(stages) if re.search(r"^(?!\s*#).*\bapk upgrade\b", s, re.M)]
    assert upgrade == [len(stages) - 1], "`apk upgrade` debe ir solo en la etapa final"
    name = re.match(r"FROM \S+[ \t]+AS[ \t]+(\S+)", stages[-1])
    assert name, "la etapa final no tiene nombre"
    data = yaml.safe_load(_read(".github/workflows/release.yml"))
    publish = [
        step["with"]
        for job in data["jobs"].values()
        for step in job.get("steps", [])
        if step.get("uses", "").startswith("docker/build-push-action@") and step["with"].get("push") is True
    ]
    assert len(publish) == 1, publish
    filters = re.split(r"[,\s]+", publish[0].get("no-cache-filters", ""))
    assert name.group(1) in filters, (name.group(1), filters)


def test_dockerfile_tiene_healthcheck_contra_api_session():
    m = re.search(r"^HEALTHCHECK .*?(?=^\S|\Z)", _read("Dockerfile"), re.M | re.S)
    assert m and "/api/session" in m.group(0) and "127.0.0.1:8088" in m.group(0)
    cmd = json.loads(re.search(r"CMD (\[.*\])", m.group(0)).group(1))  # forma exec, sin shell
    assert cmd[0] == "wget" and "python" not in cmd  # no un Python entero cada 30 s


def test_dockerignore_excluye_lo_que_no_hace_falta_y_no_el_zip_de_la_deck():
    lines = [ln.strip() for ln in _read(".dockerignore").splitlines() if ln.strip() and not ln.startswith("#")]
    for entry in ("backend/tests", "frontend/test", "frontend/src/**/*.test.mjs", "docs", "/*.md", ".github"):
        assert entry in lines, entry
    # el zip de la Deck (etapa `deck`, COPY checkpoint-deck/) incluye su README y su LICENSE
    for keep in ("checkpoint-deck/README.md", "checkpoint-deck/LICENSE"):
        for pat in lines:
            # como Docker: `*` no cruza `/`, el patrón se ancla a la raíz del contexto y excluye también lo de dentro
            rx = re.escape(pat.lstrip("/")).replace(r"\*", "[^/]*")
            assert not re.match(rx + "(/|$)", keep), (pat, keep)


def test_ci_tiene_job_docker_con_healthcheck_y_sin_tests_en_la_imagen():
    ci = _read(".github/workflows/ci.yml")
    m = re.search(r"^  docker:\n(.*?)(?=^  \S+:\n|\Z)", ci, re.M | re.S)
    assert m, "falta el job docker"
    job = m.group(1)
    assert "github.event_name != 'push' || github.ref == 'refs/heads/main'" in job
    assert "timeout-minutes:" in job
    assert re.search(r"docker/build-push-action@[0-9a-f]{40}", job) and "load: true" in job and "push: false" in job
    assert "Health.Status" in job and "healthy" in job
    assert "docker logs" in job
    # los tests no entran en la imagen: find sobre /app con salida vacía obligatoria (COPY deja el código en /app/app)
    assert re.search(r"find /app .*test_\*\.py.*conftest\.py.*\*\.test\.mjs", job, re.S)
    assert "/app/tests" not in job
    assert "ignore-error=true" in job
    loop = job.split("Arrancar el contenedor")[1].split("- name:")[0]
    assert "docker logs" not in loop


def test_ningun_workflow_fija_la_version_de_pyinstaller():
    # fuente única: packaging/windows/requirements.txt
    fijos = [wf.name for wf in WORKFLOWS if re.search(r"pyinstaller==", wf.read_text(encoding="utf-8"))]
    assert not fijos, fijos


def test_build_ps1_anade_abi3t_compat_al_path_antes_de_pyinstaller():
    # pyinstaller#9562: sin esto el hub congelado no encuentra python3t.dll (cryptography cp315-abi3.abi3t)
    ps1 = _read("packaging/windows/build.ps1")
    env_path = ps1.index("$env:PATH = ")
    assert "abi3t-compat" in ps1[:env_path]
    assert env_path < ps1.index("\npyinstaller ")
    assert "_internal/python3t.dll" in ps1


def test_ci_revisa_tipos_con_pyright_en_backend_y_core():
    jobs = yaml.safe_load(_read(".github/workflows/ci.yml"))["jobs"]
    backend = [s.get("run") for s in jobs["backend"]["steps"]]
    assert "pyright" in backend
    core = [s for s in jobs["core"]["steps"] if s.get("run") == "pyright"]
    # analiza como 3.8 desde un solo Python: no hace falta en la entrada 3.8 de la matriz
    assert [s.get("if") for s in core] == ["matrix.python-version != '3.8'"]


def test_pyright_con_la_misma_version_y_alcance_en_backend_y_core():
    core = tomllib.loads(_read("checkpoint-core/pyproject.toml"))
    pins_core = [d for d in core["project"]["optional-dependencies"]["dev"] if d.startswith("pyright")]
    pins_backend = [d for d in _read("backend/requirements-dev.txt").splitlines() if d.startswith("pyright")]
    assert pins_backend == pins_core == ["pyright==1.1.414"]

    conf = json.loads(_read("backend/pyrightconfig.json"))
    assert conf["typeCheckingMode"] == "basic"
    assert conf["include"] == ["app/shared/sync"]  # relativa: con rutas absolutas pyright analiza 0 ficheros
    assert "pythonVersion" not in conf  # la versión sale del Python que lo ejecuta (.python-version)

    conf = core["tool"]["pyright"]
    assert conf["typeCheckingMode"] == "basic"
    assert conf["include"] == ["src"]
    assert conf["pythonVersion"] == "3.8"


def test_imagen_final_sin_pip_ni_setuptools():
    # Trivy marca el setuptools que pip lleva dentro (CVE-2025-47273) y la app no necesita pip una vez construida
    stage = re.split(r"^(?=FROM )", _read("Dockerfile"), flags=re.M)[-1]
    code = re.sub(r"^\s*#.*\n", "", stage, flags=re.M).replace("\\\n", " ")
    installs = [run for run in re.findall(r"^RUN (.*)$", code, re.M) if re.search(r"\bpip install\b", run)]
    assert installs and "-r requirements.txt" in installs[-1], installs
    tail = installs[-1][installs[-1].rindex("pip install") :]
    m = re.search(r"&&\s*(?:python -m )?pip uninstall\b([^&;|]*)", tail)
    assert m and {"pip", "setuptools"} <= set(m.group(1).split()), tail


def test_ci_comprueba_que_la_imagen_no_lleva_pip_ni_setuptools():
    steps = yaml.safe_load(_read(".github/workflows/ci.yml"))["jobs"]["docker"]["steps"]
    checks = [s["run"] for s in steps if "pkg_resources" in s.get("run", "")]
    assert len(checks) == 1, "falta el paso que comprueba la ausencia de pip y setuptools"
    # sin -i, `python -` no recibe el script y el paso pasaría siempre
    assert "docker exec -i checkpoint-ci python -" in checks[0]
    # una dependencia nueva en requirements.txt tiene que añadirse también al paso
    modules = {"PyYAML": "yaml", "opentelemetry-api": "opentelemetry"}
    for req in re.findall(r"^([\w.-]+)==", _read("backend/requirements.txt"), re.M):
        assert f'"{modules.get(req, req)}"' in checks[0], f"el paso no importa {req}"
    for text in (
        '"pip"',
        '"setuptools"',
        "sysconfig",
        "::error::",
        "import_module(dep)",
        "sys.exit(1 if errors else 0)",
    ):
        assert text in checks[0], text
