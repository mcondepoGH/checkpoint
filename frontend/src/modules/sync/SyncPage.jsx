import React, { useEffect, useRef, useState } from 'react';
import EmptyState from '#src/shared/ui/EmptyState/EmptyState.jsx';
import { labelOf } from '#src/shared/lib/names.js';
import { parseRun } from '#src/shared/lib/format.js';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import { isHttpOnly, isSoloCheckpoint } from '#src/shared/lib/draft.js';
import ConflictDialog from '#src/modules/sync/components/ConflictDialog/ConflictDialog.jsx';
import HttpConflicts from '#src/modules/sync/components/HttpConflicts/HttpConflicts.jsx';
import { httpConflictItems } from '#src/modules/sync/lib/httpConflict.js';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { NO_WATCHES } from '#src/modules/sync/hooks/useWatches.js';
import {
  clock,
  groupByGame,
  httpBadge,
  resultBadge,
  httpRunStatus,
  lastHttpResult,
  watchCardClass,
  watchHealth,
  worstHealth,
} from '#src/modules/sync/lib/watch.js';
import PlayingBars from '#src/modules/sync/components/PlayingBars/PlayingBars.jsx';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Badge from '#src/shared/ui/Badge/Badge.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Checkbox from '#src/shared/ui/Checkbox/Checkbox.jsx';
import Pill from '#src/shared/ui/Pill/Pill.jsx';
import WatchBar from '#src/modules/sync/components/WatchBar/WatchBar.jsx';
import { getStatus, runSync } from '#src/shared/api/sync.js';
import { onRunError } from '#src/modules/sync/lib/run.js';
import { cachedRequest, dropCached, peekCached } from '#src/shared/lib/viewCache.js';
import Loading from '#src/shared/ui/Loading/Loading.jsx';
import { statusView } from '#src/modules/sync/lib/statusView.js';

// Estados con texto propio en el distintivo: clave `sync.state.<resultado>`; otro resultado se muestra tal cual.
const RES_KEYS = ['conflict', 'partial', 'dry-run', 'skipped'];

// Una sync deja superados el estado del hub y las versiones guardadas del juego.
const dropSynced = (game) => ['status', `versions:${game}`, `limit:${game}`].forEach(dropCached);

// Fecha ISO -> {time, date}; null si no se puede interpretar.
function splitWhen(iso, locale) {
  const d = iso ? new Date(iso) : null;
  if (!d || Number.isNaN(d.getTime())) return null;
  return {
    time: d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
    date: d.toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' }),
  };
}

function LastRun({ s, devName }) {
  const { t, locale } = useI18n();
  if (!s) return <EmptyState variant="inline" icon="⏳" title={t('sync.none.title')} text={t('sync.none.text')} />;
  const when = splitWhen(s.finished, locale);
  const parsed = parseRun(s);
  // winner/targets/offline del estado son ids de dispositivo (los mensajes ya llevan nombres)
  const winner = parsed.winner && devName(parsed.winner);
  const list = parsed.list.map(devName);
  const { planned, structured } = parsed;
  return (
    <dl className="lastrun">
      <div className="lr-row">
        <dt>{t('sync.last')}</dt>
        <dd>
          {when ? (
            <>
              <strong className="lr-time">{when.time}</strong>
              <span className="lr-date">{when.date}</span>
            </>
          ) : (
            <span>{s.finished?.replace('T', ' ') || '—'}</span>
          )}
          {s.dry_run && <span className="lr-tag">{t('common.dryRunBadge')}</span>}
        </dd>
      </div>
      {s.result === 'conflict' && (
        <div className="lr-row">
          <dt>{t('sync.conflict')}</dt>
          <dd className="lr-msg">{errText(s)}</dd>
        </div>
      )}
      {s.result === 'partial' && (
        <div className="lr-row">
          <dt>{t('sync.partial')}</dt>
          <dd className="lr-msg">{errText(s)}</dd>
        </div>
      )}
      {s.offline?.length > 0 && (
        <div className="lr-row">
          <dt>{t('sync.offline')}</dt>
          <dd className="pills">
            {s.offline.map((d) => (
              <Pill key={d}>{devName(d)}</Pill>
            ))}
          </dd>
        </div>
      )}
      {winner && (
        <div className="lr-row">
          <dt>{t('sync.winner')}</dt>
          <dd>
            <Pill highlight>{winner}</Pill>
          </dd>
        </div>
      )}
      {list.length > 0 && (
        <div className="lr-row">
          <dt>{planned ? t('sync.targets') : t('sync.updated')}</dt>
          <dd className="pills">
            {list.map((d) => (
              <Pill key={d}>{d}</Pill>
            ))}
          </dd>
        </div>
      )}
      {!structured && (s.code || s.message) && (
        <div className="lr-row">
          <dt>{t('sync.detail')}</dt>
          <dd className="lr-msg">{errText(s)}</dd>
        </div>
      )}
    </dl>
  );
}

// `watch` ({now, watches}) llega de App (useWatches): la misma consulta alimenta el contador de la cabecera.
export default function Sync({ config, watch = NO_WATCHES, onGoSettings }) {
  const { t, locale } = useI18n(); // re-renderiza al cambiar de idioma
  // Las claves de config.games/status son ids internos; en pantalla siempre el nombre.
  const games = Object.keys(config.games);
  const devName = (id) => labelOf(config.devices, id);
  const gameName = (id) => labelOf(config.games, id);
  const [dry, setDry] = useState({});
  const [status, setStatus] = useState(() => peekCached('status')); // null = aún sin respuesta
  const [active, setActive] = useState(null); // {game, lines, done}
  const [error, setError] = useState(null); // error de la API (se traduce al pintar)
  const [statusError, setStatusError] = useState(null); // aparte: refrescar no borra el error de otra acción
  const [conflict, setConflict] = useState(null); // {game, conflict}
  const [resolving, setResolving] = useState(false);
  const esRef = useRef(null);
  const logRef = useRef(null);

  const loadStatus = () =>
    cachedRequest('status', getStatus)
      .then((s) => {
        setStatus(s);
        setStatusError(null);
      })
      .catch(setStatusError);
  useEffect(() => {
    loadStatus();
    return () => esRef.current?.close();
  }, []);
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [active?.lines.length]);

  // resolution/expect: solo al resolver un conflicto desde el popup.
  const run = async (game, resolution, expect) => {
    setError(null);
    try {
      const body = { dry_run: !!dry[game] };
      if (resolution) {
        body.resolution = resolution;
        body.expect = expect;
      }
      const { run_id } = await runSync(game, body);
      dropSynced(game);
      setActive({ game, lines: [], done: false });
      esRef.current?.close();
      const es = new EventSource(`/api/runs/${run_id}/stream`);
      esRef.current = es;
      es.onmessage = (ev) => setActive((a) => ({ ...a, lines: [...a.lines, JSON.parse(ev.data)] }));
      es.addEventListener('done', (ev) => {
        es.close();
        setActive((a) => ({ ...a, done: true }));
        dropSynced(game);
        loadStatus();
        setResolving(false);
        try {
          const st = JSON.parse(ev.data);
          if (st?.result === 'conflict' && st.conflict) setConflict({ game, conflict: st.conflict });
          else setConflict(null);
        } catch {
          setConflict(null);
        }
      });
      es.onerror = () => {
        es.close();
        setResolving(false);
        setActive((a) => a && { ...a, done: true });
        dropSynced(game);
        loadStatus();
      };
    } catch (e) {
      onRunError({ setError, setResolving })(e);
    }
  };

  const byGame = groupByGame(watch.watches);
  const isOff = (g) => config.games[g].enabled === false; // juego desactivado: se ve atenuado y no se puede sincronizar
  const allOff = games.length > 0 && games.every(isOff);
  // Franja inferior de la tarjeta: estado en texto + icono (nunca solo color); la hora solo cuando aporta (jugando, sin latido).
  const watchBar = (w) => {
    const h = watchHealth(w, watch.now);
    const since = h === 'running' || h === 'stale' ? t('sync.watch.since', { time: clock(w.since, locale) }) : null;
    return (
      <WatchBar key={`${w.game}|${w.device}`} state={h} since={since}>
        {t(`sync.watch.bar.${h}`, { device: devName(w.device) })}
      </WatchBar>
    );
  };
  // Una sola insignia para ambos tipos de juego: {status, key} -> <Badge>. Otro resultado se muestra tal cual.
  const badgeOf = (b) => b && <Badge status={b.status}>{t(b.key)}</Badge>;
  const badge = (s) => {
    if (!s) return null;
    const b = resultBadge(s.result) || (RES_KEYS.includes(s.result) ? { status: s.result, key: `sync.state.${s.result}` } : null);
    return b ? badgeOf(b) : <Badge status={s.result}>{s.result}</Badge>;
  };
  // Juego solo http: la insignia sale del último resultado del plugin (el estado del hub es de ejecuciones manuales antiguas).
  const httpBadgeOf = (r) => badgeOf(httpBadge(r));
  const openConflict = (g) => {
    const c = status?.[g]?.conflict;
    if (c) setConflict({ game: g, conflict: c });
  };
  const resolve = (resolution, expect) => {
    setResolving(true);
    const g = conflict.game;
    setConflict(null);
    run(g, resolution, expect);
  };

  const view = statusView(status, statusError);

  return (
    <section className={games.length === 0 ? 'fill' : undefined}>
      <h2>{t('sync.title')}</h2>
      {error && <Alert variant="error">{errText(error)}</Alert>}
      {view.error && <Alert variant="error">{errText(view.error)}</Alert>}
      {games.length === 0 && (
        <EmptyState
          variant="page"
          icon="🎮"
          title={t('sync.noGames.title')}
          text={t('sync.noGames.text')}
          action={
            onGoSettings && (
              <Button variant="primary" onClick={onGoSettings}>
                {t('common.goSettings')}
              </Button>
            )
          }
        />
      )}
      {allOff && (
        <EmptyState
          variant="inline"
          icon="⏸️"
          title={t('sync.allOff.title')}
          text={t('sync.allOff.text')}
          action={
            onGoSettings && (
              <Button variant="primary" onClick={onGoSettings}>
                {t('common.goSettings')}
              </Button>
            )
          }
        />
      )}
      <div className="grid">
        {games.map((g) => {
          const s = status?.[g];
          const running = active && active.game === g && !active.done;
          const off = isOff(g);
          const httpOnly = isHttpOnly(config.games[g], config.devices); // sin dispositivos clásicos: el hub no puede ejecutar la sync
          const httpRes = httpOnly ? lastHttpResult(watch.results, g) : null;
          return (
            <div
              className={`${watchCardClass(worstHealth(byGame[g], watch.now) ?? (watch.playing.some((p) => p.game === g) ? 'running' : null))}${off ? ' game-disabled' : ''}`}
              key={g}
            >
              <h3 title={t('sync.idTitle', { id: g })}>
                <span className="game-name">{gameName(g)}</span>{' '}
                {off ? (
                  <Pill title={t('sync.disabled.help')}>{t('sync.disabled.label')}</Pill>
                ) : running ? (
                  <Badge status="running">{t('sync.state.running')}</Badge>
                ) : httpOnly ? (
                  httpBadgeOf(httpRes)
                ) : (
                  badge(s)
                )}
                {isSoloCheckpoint(config.games[g]) && (
                  <Pill tone="info" title={t('sync.solo.help')}>
                    <Icon name="history" />
                    {t('sync.solo.label')}
                  </Pill>
                )}
              </h3>
              <p className="muted">{config.games[g].devices.map(devName).join(' ⇄ ')}</p>
              {(((!off || s) && !httpOnly) || (httpOnly && httpRes)) && (
                <div className="game-last">
                  {(!off || s) && !httpOnly && (
                    <div
                      className={`meter ${running ? 'running' : s?.result || ''}`}
                      role="progressbar"
                      aria-label={t('sync.meterAria', { game: gameName(g) })}
                    >
                      <i />
                    </div>
                  )}
                  {view.loading && !httpOnly && <Loading />}
                  {status !== null && (!off || s) && !httpOnly && <LastRun s={s} devName={devName} />}
                  {httpOnly && httpRes && <LastRun s={httpRunStatus(httpRes)} devName={devName} />}
                </div>
              )}
              {off && <p className="muted game-off-note">{t('sync.disabled.help')}</p>}
              {!off && !httpOnly && (
                <Checkbox checked={!!dry[g]} onChange={(e) => setDry({ ...dry, [g]: e.target.checked })} label={t('common.dryRun')} />
              )}
              {!off && httpOnly && (
                <HttpConflicts
                  game={g}
                  gameName={gameName(g)}
                  items={httpConflictItems(watch, g)}
                  devName={devName}
                  onChanged={watch.refresh}
                />
              )}
              {!off && !httpOnly && s?.result === 'conflict' && !running && (
                <div className="conflict-flag" role="alert">
                  <span>
                    <b>{t('sync.flagLead')}</b> {t('sync.flagText')}
                  </span>
                  <Button onClick={() => openConflict(g)}>{t('sync.resolve')}</Button>
                </div>
              )}
              {off ? (
                onGoSettings && (
                  <Button className="game-off-actions" onClick={onGoSettings}>
                    {t('common.goSettings')}
                  </Button>
                )
              ) : httpOnly ? (
                <p className="muted">{t('sync.httpOnly')}</p>
              ) : (
                <Button variant="primary" disabled={running} onClick={() => run(g)}>
                  {running ? t('sync.running') : t('sync.run')}
                </Button>
              )}
              {byGame[g]?.map(watchBar)}
              <PlayingBars game={g} playing={watch.playing} devName={devName} />
            </div>
          );
        })}
      </div>
      {conflict && (
        <ConflictDialog
          game={gameName(conflict.game)}
          conflict={conflict.conflict}
          busy={resolving}
          onCancel={() => setConflict(null)}
          onResolve={resolve}
        />
      )}
      {active && (
        <div className="card logcard">
          <h3>{t('sync.log.title', { game: gameName(active.game), state: active.done ? t('sync.log.done') : t('sync.log.live') })}</h3>
          <pre className="log" ref={logRef}>
            {active.lines.join('\n') || t('sync.log.waiting')}
          </pre>
        </div>
      )}
    </section>
  );
}
