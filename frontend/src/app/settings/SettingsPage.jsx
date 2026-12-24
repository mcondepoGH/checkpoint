import React, { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { diffConfig, testDevice as testDeviceApi } from '#src/shared/api/config.js';
import { deviceCheckpoints, markTrash as markTrashIn } from '#src/modules/library/index.js';
import { listVersions } from '#src/modules/versions/index.js';
import { createCloudStore, uploadFailed } from '#src/modules/cloud/index.js';
import { deviceId, errorsFor, fromConfig, idOf, nameOf, pathsOf, removeDevice } from '#src/shared/lib/draft.js';
import useConfigDraft from '#src/shared/hooks/useConfigDraft.js';
import SaveDialog from '#src/app/settings/SaveDialog.jsx';
import YamlDialog from '#src/app/settings/YamlDialog.jsx';
import BackupsDialog from '#src/app/settings/BackupsDialog.jsx';
import DiffView from '#src/app/settings/DiffView.jsx';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { errorText, fieldErrorText, ui } from '#src/shared/lib/errors.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import ErrorBoundary from '#src/shared/ui/ErrorBoundary/ErrorBoundary.jsx';
import RemoveDialog from '#src/shared/ui/RemoveDialog/RemoveDialog.jsx';
import Tabs from '#src/shared/ui/Tabs/Tabs.jsx';
import { installedVersion } from '#src/shared/lib/updates.js';
import General from './GeneralTab.jsx';
import Library from './LibraryTab.jsx';
import Cloud from './CloudTab.jsx';
import Launchers from './LaunchersTab.jsx';
import Notifications from './NotificationsTab.jsx';

const SUBTABS = ['general', 'library', 'cloud', 'launchers', 'notifications'];

// Configuración con cinco subpestañas (General, Biblioteca, Copias en la nube, Lanzadores, Notificaciones; estado en memoria). Biblioteca edita el borrador de config.yaml
// (dispositivos y juegos como tarjetas, validación en vivo con el validador del backend, vista previa antes de guardar) y es la única con
// barra de guardar. Los paneles se conservan montados (el borrador sobrevive al cambiar de subpestaña) salvo Copias en la nube, Lanzadores y Notificaciones, que solo se montan
// al abrirlas (sus peticiones no se hacen antes, salvo la lectura del estado de la nube para su punto de aviso). Abre General; Biblioteca en el primer uso (`firstUse`: aún sin dispositivos).
export default function Settings({
  loaded,
  stale,
  configError,
  runtime,
  platform,
  onApplied,
  onReload,
  onDirty,
  updates,
  onUpdates,
  noLogin = false,
  firstUse = false,
  visible = true, // la pestaña Configuración está a la vista (el panel se conserva montado aunque se oculte)
}) {
  const { t } = useI18n(); // re-renderiza al cambiar de idioma: errores y mensajes se guardan sin traducir y se traducen al pintar
  const fe = (v) => fieldErrorText(v, t);
  const [tests, setTests] = useState({});
  const [dialog, setDialog] = useState(null); // {kind:'save'|'yaml'|'backups', ...}
  const [msg, setMsg] = useState(null); // {ok?, body}: `body` es un error de la API o un mensaje {code} (se traduce al pintar)
  const [busy, setBusy] = useState(false);
  const [staleDiff, setStaleDiff] = useState(null);
  const [trash, setTrash] = useState({ games: [], devices: [] }); // antes del borrador: su recarga lo vacía
  const keepDraft = useRef(false); // el próximo guardado es el de «Versiones guardadas»: el borrador de Biblioteca se conserva
  const { draft, setDraft, errors, validating, local, hasLocal, payload, dirty, patch } = useConfigDraft({
    loaded,
    runtime,
    onDirty,
    onVersionChange: (kept) => {
      setStaleDiff(null);
      if (!kept) setTrash({ games: [], devices: [] }); // el borrador se reinició: lo apuntado ya no aplica
    },
    keepDraft,
  });
  const [sub, setSub] = useState(firstUse ? 'library' : 'general');
  const [launchersSeen, setLaunchersSeen] = useState(false); // Lanzadores se monta al abrirla y sigue montada
  if (sub === 'launchers' && !launchersSeen) setLaunchersSeen(true);
  const [cloudSeen, setCloudSeen] = useState(false); // igual que Lanzadores: conserva lo escrito al cambiar de subpestaña
  if (sub === 'cloud' && !cloudSeen) setCloudSeen(true);
  // El punto de aviso se ve desde las demás subpestañas: una lectura al mostrar Configuración; el sondeo es de la subpestaña.
  const [cloud] = useState(() => createCloudStore());
  const cloudFailed = uploadFailed(useSyncExternalStore(cloud.subscribe, cloud.get, cloud.get).state);
  useEffect(() => {
    if (visible) cloud.load();
  }, [visible, cloud]);
  // «registro de Ajustes generales» (Lanzadores): cambia a General y, ya visible, baja al registro y le da el foco.
  const logPending = useRef(false);
  const showLog = () => {
    logPending.current = true;
    setSub('general');
  };
  useEffect(() => {
    if (sub !== 'general' || !logPending.current) return;
    logPending.current = false;
    const title = document.getElementById('autosynclog-title');
    if (!title) return;
    document.getElementById('autosync-log')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
    title.focus({ preventScroll: true });
  }, [sub]);
  useEffect(() => {
    if (firstUse) setSub('library'); // el primer uso se conoce al cargar la configuración, con Settings ya montado
  }, [firstUse]);
  // Juegos para Lanzadores (selector de juego): dispositivos con nombre e id (los que el lanzador puede indicar en ?device=).
  const launcherGames = useMemo(
    () =>
      draft.games.map((g) => ({
        sel: g.id || g.key,
        id: g.id,
        name: g.name,
        process: g.process,
        enabled: g.enabled !== false,
        devices: [g.a, g.b]
          .map((k) => {
            const dv = draft.devices.find((d) => d.key === k);
            return {
              id: deviceId(draft, k),
              name: nameOf(draft, k),
              http: dv?.http === true,
              agent: dv?.agent,
              local: dv?.local === true,
              os: dv?.os,
            };
          })
          .filter((d) => d.id && d.name),
      })),
    [draft],
  );
  // Dispositivo en trámite de quitar ({dev, used, count}) y lo que se moverá a la papelera al guardar ({games, devices}: ids).
  const [removing, setRemoving] = useState(null);
  const markTrash = (kind, id) => setTrash((tr) => markTrashIn(tr, kind, id));
  const checking = useRef(false);
  // Con checkpoints o con juegos que lo usan sale el popup (sustituye al confirm); si no, se quita sin preguntar.
  const delDevice = async (dev) => {
    if (checking.current || removing) return; // ya hay una consulta o un popup en curso
    checking.current = true;
    const using = draft.games.filter((g) => g.a === dev.key || g.b === dev.key);
    const used = using.map((g) => g.name || t('common.unnamed'));
    let count = 0;
    if (dev.id) {
      try {
        const lists = await Promise.all(using.filter((g) => g.id).map((g) => listVersions(g.id)));
        count = deviceCheckpoints(lists, dev.id);
      } catch {
        count = null; // sin número: el popup sale igual para no perder la opción
      }
    }
    checking.current = false;
    if (count === 0 && !used.length) setDraft((d) => removeDevice(d, dev.key));
    else setRemoving({ dev, used, count });
  };
  const dropDevice = (trashIt) => {
    if (trashIt && removing.dev.id) markTrash('devices', removing.dev.id);
    setDraft((d) => removeDevice(d, removing.dev.key));
    setRemoving(null);
  };

  const testDevice = async (dev) => {
    setTests((prev) => ({ ...prev, [dev.key]: { busy: true } }));
    let r;
    try {
      // «Este equipo»: sin SSH; se comprueban las carpetas de saves de los juegos que lo usan.
      r = await testDeviceApi(
        dev.local
          ? { device: { name: dev.name || 'prueba', local: true, os: dev.os }, paths: pathsOf(draft, dev.key) }
          : { device: { name: dev.name || 'prueba', host: dev.host, user: dev.user, os: dev.os, port: Number(dev.port) || dev.port } },
      );
    } catch (e) {
      r = { ok: false, code: e.code, params: e.params, message: e.message };
    }
    setTests((prev) => ({ ...prev, [dev.key]: r }));
  };

  const hasErrors = Object.keys(errors).length > 0 || hasLocal;
  const canSave = dirty && !hasErrors && !validating && !busy && !stale;

  const openSave = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await diffConfig({ config: payload });
      setDialog({ kind: 'save', diff: r.diff, version: r.version, config: payload });
    } catch (e) {
      setMsg({ body: e });
    } finally {
      setBusy(false);
    }
  };

  const applied = (r, text, warn) => {
    setDialog(null);
    setTrash({ games: [], devices: [] });
    setMsg(warn ? { body: warn } : { ok: true, body: text });
    onApplied({ version: r.version, config: r.config });
  };

  // «Versiones guardadas» (General) guarda por su cuenta: el borrador de Biblioteca se conserva, solo toma el nuevo límite.
  const versionsSaved = (r) => {
    keepDraft.current = true;
    onApplied({ version: r.version, config: r.config });
  };

  const showStaleDiff = async () => {
    try {
      setStaleDiff((await diffConfig({ config: payload })).diff);
    } catch (e) {
      setMsg({ body: e });
    }
  };

  // Los errores del backend cuelgan del id interno: devices.<id>.<campo>
  const devErrs = (d) => errorsFor(errors, `devices.${idOf(d, 'dispositivo')}`, fe);
  const gameErrs = (g) => errorsFor(errors, `games.${idOf(g, 'juego')}`, fe);
  const generalError = fe(errors['']);

  // Chip de errores de la barra: salta al primer campo con error (o a la alerta general) y le da el foco.
  const rootRef = useRef(null);
  const errorCount = Math.max(Object.keys(errors).length, Object.keys(local).length);
  const jumpToError = () => {
    const el = rootRef.current?.querySelector('.field.has-error :is(input, select), .alert.error[role="alert"]');
    if (!el) return;
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    if (typeof el.focus === 'function' && el.matches('input, select')) el.focus({ preventScroll: true });
  };

  return (
    <section aria-labelledby="cfg-title" ref={rootRef}>
      <h2 id="cfg-title">{t('settings.title')}</h2>

      {configError && (
        <Alert variant="error" role="alert">
          {t('settings.invalid', { cause: errorText(configError, t) })}
        </Alert>
      )}
      {stale && (
        <Alert variant="warn" role="alert">
          <strong>{t('settings.stale.lead')}</strong> {t('settings.stale.text')}
          <div className="row">
            <Button onClick={onReload}>{t('settings.stale.reload')}</Button>
            <Button onClick={showStaleDiff}>{t('settings.stale.diff')}</Button>
          </div>
          {staleDiff && <DiffBox diff={staleDiff} />}
        </Alert>
      )}
      {generalError && (
        <Alert variant="error" role="alert">
          {generalError}
        </Alert>
      )}
      <div role="status" aria-live="polite">
        {msg && <Alert variant={msg.ok ? 'ok' : 'error'}>{errText(msg.body)}</Alert>}
      </div>

      <Tabs
        variant="subnav"
        keepMounted
        label={t('settings.subtabs.aria')}
        value={sub}
        onChange={setSub}
        tabs={SUBTABS.map((id) => ({
          id,
          label: t(`settings.subtabs.${id}.full`),
          short: t(`settings.subtabs.${id}.short`),
          dot:
            (id === 'library' && dirty && t('settings.subtabs.dirty')) ||
            (id === 'cloud' && cloudFailed && t('settings.subtabs.cloudDot')) ||
            undefined,
        }))}
        panels={{
          general: (
            <General
              loaded={loaded}
              onVersionsSaved={versionsSaved}
              onReload={onReload}
              updates={updates}
              onUpdates={onUpdates}
              noLogin={noLogin}
              active={visible && sub === 'general'}
            />
          ),
          library: (
            <ErrorBoundary version={installedVersion(updates)}>
              <Library
                draft={draft}
                setDraft={setDraft}
                patch={patch}
                local={local}
                devErrs={devErrs}
                gameErrs={gameErrs}
                runtime={runtime}
                platform={platform}
                tests={tests}
                onTest={testDevice}
                onDelDevice={delDevice}
                onTrashMark={markTrash}
                listVersions={listVersions}
                active={sub === 'library'}
                onReload={onReload}
                bar={{
                  hasErrors,
                  validating,
                  dirty,
                  canSave,
                  errorCount,
                  jumpToError,
                  onBackups: () => setDialog({ kind: 'backups' }),
                  onYaml: () => setDialog({ kind: 'yaml', config: payload }),
                  onDiscard: () => {
                    setDraft(fromConfig(loaded.config));
                    setTrash({ games: [], devices: [] });
                    setMsg(null);
                  },
                  onSave: openSave,
                }}
              />
            </ErrorBoundary>
          ),
          cloud: cloudSeen ? <Cloud active={visible && sub === 'cloud'} store={cloud} /> : null,
          launchers: launchersSeen ? <Launchers active={visible && sub === 'launchers'} games={launcherGames} onShowLog={showLog} /> : null,
          notifications: sub === 'notifications' ? <Notifications /> : null,
        }}
      />

      {dialog?.kind === 'save' && (
        <SaveDialog
          config={dialog.config}
          diff={dialog.diff}
          baseVersion={loaded.version}
          trash={trash}
          onSaved={(r, warn) => applied(r, ui('settings.saved'), warn)}
          onReload={() => {
            setDialog(null);
            onReload();
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {removing && (
        <RemoveDialog
          title={t('removeDialog.titleDevice', { device: removing.dev.name || t('common.unnamed') })}
          usedBy={removing.used.length ? t('removeDialog.usedBy', { games: removing.used.join(', ') }) : null}
          count={removing.count}
          onCancel={() => setRemoving(null)}
          onKeep={() => dropDevice(false)}
          onTrash={() => dropDevice(true)}
        />
      )}
      {dialog?.kind === 'yaml' && <YamlDialog config={dialog.config} onClose={() => setDialog(null)} />}
      {dialog?.kind === 'backups' && (
        <BackupsDialog
          baseVersion={loaded.version}
          dirty={dirty}
          onRestored={(r) => applied(r, ui('settings.restored'))}
          onClose={() => setDialog(null)}
        />
      )}
    </section>
  );
}

function DiffBox({ diff }) {
  return (
    <div className="diffbox">
      <DiffView diff={diff} />
    </div>
  );
}
