import React, { useEffect, useId, useState } from 'react';
import { api as realApi } from '#src/shared/lib/api.js';
import { getApiKey } from '#src/shared/api/profile.js';
import { isInsecure, onApiKeyChange } from '#src/shared/lib/apikey.js';
import {
  LAUNCHERS,
  clientCommandsFor,
  commandsFor,
  loadHubUrl,
  normalizeHubUrl,
  safeUrl,
  saveHubUrl,
} from '#src/modules/launchers/lib/launchers.js';
import { errText, rich, useI18n } from '#src/shared/hooks/useI18n.js';
import Field from '#src/shared/ui/Field/Field.jsx';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import CopyBox from '#src/shared/ui/CopyBox/CopyBox.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import Select from '#src/shared/ui/Select/Select.jsx';
import Tabs from '#src/shared/ui/Tabs/Tabs.jsx';
import Loading from '#src/shared/ui/Loading/Loading.jsx';
import './_launcher-block.scss';
import './_launchers.scss';
import DeviceSelect from '#src/modules/launchers/components/DeviceSelect/DeviceSelect.jsx';
import { storeOf } from '#src/shared/lib/storage.js';
import { DEVICE_BADGE_KEY, deviceKind } from '#src/shared/lib/devicekind.js';

const storage = () => storeOf(globalThis.window);
const defaultUrl = () => (typeof window !== 'undefined' ? window.location.origin : '');

// Subpestaña «Lanzadores»: UN bloque con los selectores de juego y de dispositivo, las pestañas de plataforma (Steam/Lutris/Heroic/Otros)
// y la orden del par elegido, lista para copiar (con la API key del usuario en SSH o local). Al final, un enlace al registro de General.
// `games`: [{ sel (clave única), id, name, process, enabled (false = desactivado), devices: [{ id, name, http?, agent?, local?, os? }] }] (`id` vacío = sin guardar: no da comandos).
// `active`: panel abierto (solo entonces pide la key).
// `defaultHub`: URL por defecto (si no, el origen de la página). `initial` ({ key, loaded, error }) y `api`
// permiten pintar cada estado en pruebas sin red; `initialTab` abre otra pestaña de plataforma; `initialGame` (sel) abre otro juego e `initialDeviceOpen` abre la lista de dispositivos (pruebas).
// `onShowLog`: pasa a General y lleva al registro de ejecuciones (donde salen los avisos de los lanzadores).
export default function LauncherBlock({
  games,
  active,
  initial = null,
  api = realApi,
  defaultHub,
  initialTab = LAUNCHERS[0],
  initialGame,
  initialDeviceOpen = false,
  onShowLog,
}) {
  const { t } = useI18n();
  const [keyState, setKeyState] = useState(
    initial
      ? { loaded: !!initial.loaded, key: initial.key ?? null, error: initial.error ?? null }
      : { loaded: false, key: null, error: null },
  );
  const [hubUrl, setHubUrl] = useState(() => loadHubUrl(storage(), defaultHub ?? defaultUrl()));
  const [tab, setTab] = useState(initialTab);
  const [gameSel, setGameSel] = useState(initialGame ?? '');

  const [rev, setRev] = useState(0); // cambia cuando se genera o se quita la key
  useEffect(
    () =>
      onApiKeyChange(() => {
        setKeyState({ loaded: false, key: null, error: null });
        setRev((n) => n + 1);
      }),
    [],
  );

  useEffect(() => {
    if (!active || initial) return undefined;
    let alive = true;
    getApiKey(api)
      .then((r) => alive && setKeyState({ loaded: true, key: r.exists ? r.key : null, error: null }))
      .catch((error) => alive && setKeyState((prev) => (prev.key ? prev : { loaded: true, key: null, error }))); // no borra la ya pintada
    return () => {
      alive = false;
    };
  }, [active, rev]); // eslint-disable-line react-hooks/exhaustive-deps

  const onUrl = (e) => {
    setHubUrl(e.target.value);
    const n = normalizeHubUrl(e.target.value);
    if (n) saveHubUrl(storage(), n);
  };
  const url = normalizeHubUrl(hubUrl);
  const insecure = url ? isInsecure(safeUrl(url)) : false;
  // La URL del hub solo la usan las órdenes de API (SSH o local): sin ninguno de esos dispositivos no se muestra.
  const usesApi = games.some((g) => (g.devices || []).some((d) => ['ssh', 'local'].includes(deviceKind(d))));
  const game = games.find((g) => (g.sel ?? g.id) === gameSel) || games[0];

  let body;
  if (!games.length) body = <Alert variant="info">{t('launcher.noGames')}</Alert>;
  else if (keyState.error)
    body = (
      <Alert variant="error" compact role="alert">
        {errText(keyState.error)}
      </Alert>
    );
  else {
    body = (
      <>
        {usesApi && (
          <>
            <Field label={t('launcher.hubUrl')} hint={t('launcher.hubUrlHint')} error={url ? undefined : t('launcher.invalidUrl')}>
              {(p) => <Input {...p} value={hubUrl} onChange={onUrl} inputMode="url" />}
            </Field>
            {insecure && (
              <Alert variant="warn" compact>
                <Icon name="alert" />
                <span>{t('profile.apikey.insecure')}</span>
              </Alert>
            )}
          </>
        )}
        <GamePanel
          games={games}
          game={game}
          onGame={setGameSel}
          tab={tab}
          onTab={setTab}
          url={url}
          apiKey={keyState.key}
          keyLoaded={keyState.loaded}
          deviceOpen={initialDeviceOpen}
        />
      </>
    );
  }
  return (
    <div className="launcher">
      <small className="muted">{t('launcher.hint')}</small>
      {body}
      <LogNote onShowLog={onShowLog} />
    </div>
  );
}

// «Los avisos de los lanzadores salen en el registro de Ajustes generales.»: el nombre del registro es un botón-enlace.
const LINK_MARK = '\u0001';
function LogNote({ onShowLog }) {
  const { t } = useI18n();
  const [before, after] = t('launcher.logNote', { link: LINK_MARK }).split(LINK_MARK);
  const label = t('launcher.logLink');
  return (
    <small className="muted launcher-lognote">
      {before}
      {onShowLog ? (
        <button type="button" className="launcher-log-link" onClick={onShowLog}>
          {label}
        </button>
      ) : (
        label
      )}
      {after}
    </small>
  );
}

// Juego y dispositivo elegidos: selectores, pestañas de plataforma y orden.
function GamePanel({ games, game, onGame, tab, onTab, url, apiKey, keyLoaded, deviceOpen }) {
  const { t } = useI18n();
  const uid = useId();
  // La Deck con plugin sincroniza sola (el hub responde 400 `err.hook.device_push_only` a `opened`): sin órdenes.
  const allDevices = game.devices || [];
  const devices = allDevices.filter((d) => d.agent !== 'deck');
  const gameId = game.id || '';
  const [device, setDevice] = useState(devices[0]?.id || '');
  const devKey = devices.map((d) => d.id).join('|');
  const name = game.name || t('common.unnamed');
  const disabled = game.enabled === false;

  // Al cambiar de juego, si el dispositivo elegido no está en el nuevo, pasa al primero válido.
  useEffect(() => {
    if (!devices.some((d) => d.id === device)) setDevice(devices[0]?.id || '');
  }, [devKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const current = devices.find((d) => d.id === device) || devices[0];
  const kind = current ? deviceKind(current) : null;
  let cmdsView = null;
  if (!gameId) cmdsView = <Alert variant="info">{t('launcher.saveFirst')}</Alert>;
  else if (!allDevices.length) cmdsView = <Alert variant="info">{t('launcher.noDevices')}</Alert>;
  else if (!devices.length) cmdsView = <Alert variant="info">{t('launcher.deckOnly')}</Alert>;
  // Steam en Windows sin checkpoint-client (SSH o local): no hay orden que dar.
  else if (tab === 'steam' && current.os === 'windows' && ['ssh', 'local'].includes(kind))
    cmdsView = <Alert variant="info">{t('launcher.steamWindows')}</Alert>;
  else {
    // Cliente y http sin `agent` (desconocido): órdenes de checkpoint-client (la API key de usuario no sirve contra un dispositivo http:
    // el hub responde 400 `err.hook.device_push_only`); SSH o local: llamada a la API.
    const variant = kind === 'client' || kind === 'unknown' ? 'client' : 'api';
    const cmds =
      variant === 'client'
        ? clientCommandsFor(tab, { game: gameId, os: current.os })
        : url && apiKey
          ? commandsFor(tab, { url, key: apiKey, game: gameId, device, os: current.os })
          : null;
    const platform = t(`launcher.tab.${tab}`);
    const whereId = `${uid}-where`;
    const where =
      variant === 'client'
        ? `${t(`launcher.whereClient.${tab}`)} ${t('launcher.closeNoteClient')}`
        : `${t(`launcher.where.${tab}`)} ${t('launcher.closeNote')}`;
    const commands =
      variant === 'api' && !keyLoaded ? (
        <Loading />
      ) : (
        <>
          {variant === 'api' && !apiKey && <Alert variant="info">{t('launcher.noKey')}</Alert>}
          {cmds &&
            cmds.map((c) => (
              <div key={`${tab}-${c.id}`} className="launcher-cmd">
                {cmds.length > 1 && <span className="launcher-cmd-title">{t(`launcher.cmd.${c.id}`)}</span>}
                <CopyBox
                  value={c.text}
                  label={t('launcher.cmdAria', { launcher: platform, game: name })}
                  describedBy={whereId}
                  what={t(c.script ? 'launcher.copyWhatScript' : cmds.length > 1 ? 'launcher.copyWhatCmd' : 'launcher.copyWhat', {
                    launcher: platform,
                    cmd: t(`launcher.cmd.${c.id}`),
                    game: name,
                  })}
                />
              </div>
            ))}
          {variant === 'api' && cmds?.some((c) => c.script) && <small className="muted">{t('launcher.scriptKeyNote')}</small>}
          {cmds && (
            <small className="muted launcher-note" id={whereId}>
              {where}
            </small>
          )}
        </>
      );
    cmdsView = (
      <>
        {commands}
        {kind === 'unknown' && <small className="muted">{rich(t('device.http.relink'))}</small>}
        {variant === 'api' && !game.process?.trim() && (
          <Alert variant="warn" compact>
            <Icon name="alert" />
            <span>{rich(t('launcher.noProcess'))}</span>
          </Alert>
        )}
      </>
    );
  }
  return (
    <div className="launcher-panel">
      <div className="launcher-pickers">
        <Field label={t('launcher.game')}>
          {(p) => (
            <Select
              {...p}
              value={game.sel ?? game.id}
              onChange={(e) => onGame(e.target.value)}
              options={games.map((g) => ({
                value: g.sel ?? g.id,
                label: `${g.name || t('common.unnamed')}${g.enabled === false ? ` · ${t('game.disabledTag')}` : ''}`,
              }))}
            />
          )}
        </Field>
        {current && (
          <>
            <Field label={t('launcher.device')}>
              {(p) => (
                <DeviceSelect
                  {...p}
                  value={current.id}
                  onChange={setDevice}
                  open={deviceOpen}
                  options={devices.map((d) => ({ value: d.id, label: d.name, tag: t(DEVICE_BADGE_KEY[deviceKind(d)]) }))}
                />
              )}
            </Field>
          </>
        )}
      </div>
      {disabled && (
        <Alert variant="info" compact>
          {t('launcher.disabledNote')}
        </Alert>
      )}
      <Tabs
        label={t('launcher.tabsAria')}
        value={tab}
        onChange={onTab}
        tabs={LAUNCHERS.map((id) => ({ id, label: t(`launcher.tab.${id}`) }))}
      >
        <div className="launcher-body">{cmdsView}</div>
      </Tabs>
    </div>
  );
}
