import React, { useEffect, useId, useState } from 'react';
import { api as realApi } from '#src/lib/api.js';
import { getApiKey } from '#src/lib/api/profile.js';
import { hookStatus } from '#src/lib/api/sync.js';
import { isInsecure } from '#src/lib/apikey.js';
import { RESULT_TEXT, resultText } from '#src/lib/format.js';
import { LAUNCHERS, ago, clientCommandsFor, commandsFor, loadHubUrl, normalizeHubUrl, safeUrl, saveHubUrl } from './launchers.js';
import { errText, rich, useI18n } from '#src/hooks/useI18n.js';
import Field from '#src/components/ui/Field.jsx';
import Icon from '#src/components/ui/Icon.jsx';
import { Alert, Badge, CopyBox, Input, Select, Tabs } from '#src/components/ui/index.js';
import { DEVICE_BADGE_KEY, deviceKind } from '#src/lib/devicekind.js';

const POLL_MS = 15000;
const storage = () => {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
};
const defaultUrl = () => (typeof window !== 'undefined' ? window.location.origin : '');

// Subpestaña «Lanzadores»: UN bloque con los selectores de juego y de dispositivo, las pestañas de plataforma (Steam/Lutris/Heroic/Windows)
// y la orden del par elegido, lista para copiar (con la API key del usuario en SSH o local), más el último aviso por dispositivo.
// `games`: [{ sel (clave única), id, name, process, enabled (false = desactivado), devices: [{ id, name, http?, agent?, local?, os? }] }] (`id` vacío = sin guardar: no da comandos).
// `active`: panel abierto (solo entonces pide la key y consulta el estado del juego elegido, cada 15 s).
// `defaultHub`: URL por defecto (si no, el origen de la página). `initial` ({ key, loaded, status: { [idJuego]: estado }, error }) y `api`
// permiten pintar cada estado en pruebas sin red; `now` fija la hora; `initialTab` abre otra pestaña de plataforma;
// `initialGame` (sel) abre otro juego (pruebas).
export default function LauncherBlock({
  games,
  active,
  initial = null,
  api = realApi,
  now,
  defaultHub,
  initialTab = LAUNCHERS[0],
  initialGame,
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

  useEffect(() => {
    if (!active || initial) return undefined;
    let alive = true;
    getApiKey(api)
      .then((r) => alive && setKeyState({ loaded: true, key: r.exists ? r.key : null, error: null }))
      .catch((error) => alive && setKeyState({ loaded: true, key: null, error }));
    return () => {
      alive = false;
    };
  }, [active]); // eslint-disable-line react-hooks/exhaustive-deps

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
  else if (!keyState.loaded)
    body = (
      <small className="muted" role="status">
        {t('common.loading')}
      </small>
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
          active={active}
          initial={initial}
          api={api}
          now={now}
        />
      </>
    );
  }
  return (
    <div className="launcher">
      <small className="muted">{t('launcher.hint')}</small>
      {body}
    </div>
  );
}

// Juego y dispositivo elegidos: selectores, pestañas de plataforma, orden y último aviso por dispositivo.
function GamePanel({ games, game, onGame, tab, onTab, url, apiKey, active, initial, api, now }) {
  const { t, locale } = useI18n();
  const uid = useId();
  // La Deck con plugin sincroniza sola (el hub responde 400 `err.hook.device_push_only` a `opened`): sin órdenes.
  const allDevices = game.devices || [];
  const devices = allDevices.filter((d) => d.agent !== 'deck');
  const gameId = game.id || '';
  const [device, setDevice] = useState(devices[0]?.id || '');
  const [fetched, setFetched] = useState(null);
  const status = initial ? (initial.status?.[gameId] ?? null) : fetched;
  const devKey = devices.map((d) => d.id).join('|');
  const name = game.name || t('common.unnamed');
  const disabled = game.enabled === false;

  // Al cambiar de juego, si el dispositivo elegido no está en el nuevo, pasa al primero válido.
  useEffect(() => {
    if (!devices.some((d) => d.id === device)) setDevice(devices[0]?.id || '');
  }, [devKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setFetched(null);
    if (!active || initial || !gameId) return undefined;
    let alive = true;
    const load = () => {
      if (typeof document !== 'undefined' && document.hidden) return;
      hookStatus(gameId, api)
        .then((r) => alive && setFetched(r))
        .catch(() => alive && setFetched(null));
    };
    load();
    const timer = setInterval(load, POLL_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [active, gameId]); // eslint-disable-line react-hooks/exhaustive-deps

  const when = now || new Date();
  const lines = devices
    .map((d) => {
      // La vigilancia (`launcher.watch.*`) es del hub y solo de SSH o local: el cliente vigila él mismo.
      const s = status?.devices?.find((x) => x.device === d.id);
      if (!s) return null;
      const w = s.watching && !d.http ? ` · ${t(`launcher.watch.${s.watching.state}`)}` : '';
      if (!s.last)
        return (
          <li key={d.id}>
            {t('launcher.lastNone', { device: d.name })}
            {w}
          </li>
        );
      const trigger = t(`autolog.trigger.${s.last.trigger}`);
      const outcome = RESULT_TEXT[s.last.outcome] ? resultText(s.last.outcome, t) : String(s.last.outcome ?? '—');
      const why = s.last.code ? errText(s.last) : ''; // motivo si el último aviso fue un descarte u omisión (err.hook.*)
      return (
        <li key={d.id}>
          {t('launcher.last', { device: d.name, trigger, ago: ago(s.last.at, when, locale), outcome })}
          {why ? ` · ${why}` : ''}
          {w}
        </li>
      );
    })
    .filter(Boolean);

  const current = devices.find((d) => d.id === device) || devices[0];
  const kind = current ? deviceKind(current) : null;
  let cmdsView = null;
  if (!gameId) cmdsView = <Alert variant="info">{t('launcher.saveFirst')}</Alert>;
  else if (!allDevices.length) cmdsView = <Alert variant="info">{t('launcher.noDevices')}</Alert>;
  else if (!devices.length) cmdsView = <Alert variant="info">{t('launcher.deckOnly')}</Alert>;
  else {
    // Cliente y http sin `agent` (desconocido): órdenes de checkpoint-client (la API key de usuario no sirve contra un dispositivo http:
    // el hub responde 400 `err.hook.device_push_only`); SSH o local: llamada a la API.
    const variant = kind === 'client' || kind === 'unknown' ? 'client' : 'api';
    const cmds =
      variant === 'client'
        ? clientCommandsFor(tab, { game: gameId, os: current.os })
        : url && apiKey
          ? commandsFor(tab, { url, key: apiKey, game: gameId, device })
          : null;
    const platform = t(`launcher.tab.${tab}`);
    const whereId = `${uid}-where`;
    const where =
      variant === 'client'
        ? `${t(`launcher.whereClient.${tab}`)} ${t('launcher.closeNoteClient')}`
        : `${t(`launcher.where.${tab}`)} ${t('launcher.closeNote')}`;
    const commands = (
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
        {lines.length > 0 && (
          <div>
            <span className="launcher-cmd-title">{t('launcher.lastTitle')}</span>
            <ul className="launcher-last" aria-live="polite">
              {lines}
            </ul>
          </div>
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
                <Select
                  {...p}
                  value={current.id}
                  onChange={(e) => setDevice(e.target.value)}
                  options={devices.map((d) => ({ value: d.id, label: `${d.name} · ${t(DEVICE_BADGE_KEY[deviceKind(d)])}` }))}
                />
              )}
            </Field>
            <Badge>{t(DEVICE_BADGE_KEY[kind])}</Badge>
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
