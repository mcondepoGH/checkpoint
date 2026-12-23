import React, { useEffect, useRef, useState } from 'react';
import { labelOf } from '#src/shared/lib/names.js';
import EmptyState from '#src/shared/ui/EmptyState/EmptyState.jsx';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Select from '#src/shared/ui/Select/Select.jsx';
import { deleteVersion, getVersionsLimit, listVersions, restoreVersion } from '#src/modules/versions/api/versions.js';
import { listOrphans } from '#src/shared/api/orphans.js';
import DeleteVersionDialog from '#src/modules/versions/components/DeleteVersionDialog/DeleteVersionDialog.jsx';
import VersionList from '#src/modules/versions/components/VersionList/VersionList.jsx';
import { nextFocusIndex, runDelete } from '#src/modules/versions/lib/deleteVersion.js';
import { ifCurrent } from '#src/modules/versions/lib/ifCurrent.js';
import { forGame, versionsView } from '#src/modules/versions/lib/versionsView.js';
import { watchLatest } from '#src/modules/versions/lib/versionsWatch.js';
import Loading from '#src/shared/ui/Loading/Loading.jsx';
import { cachedRequest, dropCached, peekCached } from '#src/shared/lib/viewCache.js';

// Aviso de datos sin dispositivo ni juego, con enlace a Configuración > General (donde se revisan y se mueven a la papelera).
export function OrphansNotice({ count, onGoSettings }) {
  const { t } = useI18n();
  return (
    <Alert variant="info" compact className="orphans-notice">
      <span>{t('versions.orphans', { count })}</span>
      {onGoSettings && (
        <Button variant="ghost" onClick={onGoSettings}>
          {t('versions.orphansGo')}
        </Button>
      )}
    </Alert>
  );
}

// Lo último conocido de un juego; `null` = aún sin respuesta. Sin juego no hay nada que pedir.
const knownOf = (game) =>
  game ? { game, list: peekCached(`versions:${game}`), limit: peekCached(`limit:${game}`) } : { game, list: [], limit: false };

export default function Versions({ config, onGoSettings }) {
  const { t } = useI18n();
  const games = Object.keys(config.games);
  const [picked, setGame] = useState(games[0] || '');
  // Juego efectivo: si el elegido ya no existe (p. ej. se borró), cae al primero de la lista (o '' sin juegos).
  const game = games.includes(picked) ? picked : games[0] || '';
  const [shown, setShown] = useState(() => knownOf(game));
  // Al cambiar de juego no se pinta ni un instante lo del anterior.
  if (shown.game !== game) setShown(knownOf(game));
  const { list, limit } = shown; // limit false = sin juego
  const setList = (g) => (v) => setShown((s) => forGame(s, g, { list: v }));
  const setLimit = (g) => (v) => setShown((s) => forGame(s, g, { limit: v }));
  const [msg, setMsg] = useState(null); // {error?, body}: `body` es un error o respuesta con {code, params} (se traduce al pintar)
  const [toDelete, setToDelete] = useState(null); // versión ({version, sources}) pendiente de confirmar para la papelera
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);
  const [orphans, setOrphans] = useState(0); // elementos sin dispositivo ni juego en el hub (aviso con enlace a Configuración)

  // Juego elegido ahora: las respuestas de otro juego (elegido antes y más lento) no se pintan.
  const gameRef = useRef(game);
  useEffect(() => {
    gameRef.current = game;
  }, [game]);
  const current = () => gameRef.current;
  const load = (g) => {
    if (!g) return;
    cachedRequest(`versions:${g}`, () => listVersions(g))
      .then(setList(g))
      .catch(ifCurrent(current, g, (e) => setMsg({ error: true, body: e })));
  };
  const loadLimit = (g) => {
    if (!g) return;
    cachedRequest(`limit:${g}`, () => getVersionsLimit(g))
      .then(setLimit(g))
      .catch(ifCurrent(current, g, (e) => setMsg({ error: true, body: e }))); // el límite ya conocido se conserva
  };
  // Tras restaurar o borrar, lo guardado está superado.
  const reload = (g) => {
    dropCached(`versions:${g}`);
    dropCached(`limit:${g}`);
    load(g);
    loadLimit(g);
  };
  useEffect(() => {
    load(game);
    loadLimit(game);
  }, [game, config]);

  useEffect(() => {
    let alive = true;
    listOrphans()
      .then((r) => alive && setOrphans(r.items.length))
      .catch(() => {}); // el aviso es secundario: un fallo no molesta
    return () => {
      alive = false;
    };
  }, []);

  // La lista se refresca sola cuando aparece una versión nueva (p. ej. el checkpoint de cierre de un juego): se vigila la
  // más reciente cada ~15 s, solo con la pestaña visible y mientras esta página está montada.
  useEffect(() => {
    if (!game) return undefined;
    return watchLatest(
      () => getVersionsLimit(game),
      (l) => {
        setLimit(game)(l);
        load(game);
      },
    );
  }, [game, config]);

  const restore = async (version, source, sourceName) => {
    if (!window.confirm(t('versions.confirm', { version, source: sourceName }))) return;
    try {
      const r = await restoreVersion(game, version, source);
      setMsg({ body: r });
      reload(game);
    } catch (e) {
      setMsg({ error: true, body: e });
    }
  };

  // Tras eliminar, el foco pasa a la X que ocupa su sitio (o al título si no queda ninguna): el botón pulsado ya no existe.
  const focusAt = useRef(null);
  const titleRef = useRef(null);
  const sectionRef = useRef(null);
  useEffect(() => {
    if (focusAt.current === null) return;
    const xs = sectionRef.current?.querySelectorAll('[data-version-delete]') ?? [];
    const i = nextFocusIndex(xs.length, focusAt.current);
    focusAt.current = null;
    (i >= 0 ? xs[i] : titleRef.current)?.focus();
  }, [list]);

  const askDelete = (v) => {
    setDeleteError(null);
    setToDelete(v);
  };
  const confirmDelete = () => {
    const index = list.findIndex((v) => v.version === toDelete.version);
    return runDelete(() => deleteVersion(game, toDelete.version), {
      setBusy: setDeleting,
      setError: setDeleteError,
      close: () => {
        focusAt.current = Math.max(index, 0);
        setToDelete(null);
        setMsg(null);
      },
      reload: () => reload(game),
    });
  };

  const { empty, pending } = versionsView({ list, limit, error: msg?.error });

  return (
    <section ref={sectionRef} className={!list?.length && !limit?.current ? 'fill' : undefined}>
      <div className="row between versions-head">
        <h2 ref={titleRef} tabIndex={-1}>
          {t('versions.title')}
        </h2>
        {games.length > 0 && (
          <Select
            aria-label={t('versions.gameAria')}
            value={game}
            onChange={(e) => {
              setGame(e.target.value);
              setMsg(null);
            }}
            options={games.map((g) => ({
              value: g,
              label: labelOf(config.games, g) + (config.games[g].enabled === false ? ` ${t('versions.disabledSuffix')}` : ''),
            }))}
          />
        )}
      </div>
      {limit && game && (
        <p className="muted versions-limit">
          {limit.max === 0
            ? t('versions.limit.unlimited', { count: limit.count })
            : t('versions.limit.max', { count: limit.count, max: limit.max })}
          {limit.override ? t('versions.limit.override') : t('versions.limit.global')}
        </p>
      )}
      {game && config.games[game]?.enabled === false && (
        <Alert variant="info" compact>
          {t('versions.disabledNote')}
        </Alert>
      )}
      {orphans > 0 && <OrphansNotice count={orphans} onGoSettings={onGoSettings} />}
      {msg && <Alert variant={msg.error ? 'error' : 'ok'}>{errText(msg.body)}</Alert>}
      {pending && <Loading />}
      {empty &&
        (games.length === 0 ? (
          <EmptyState
            variant="page"
            icon="🎮"
            title={t('sync.noGames.title')}
            text={t('versions.noGames.text')}
            action={
              onGoSettings && (
                <Button variant="primary" onClick={onGoSettings}>
                  {t('common.goSettings')}
                </Button>
              )
            }
          />
        ) : (
          <EmptyState variant="page" icon="🗂️" title={t('versions.none.title')} text={t('versions.none.text')} />
        ))}
      <VersionList current={limit?.current} list={list ?? []} onRestore={restore} onDelete={askDelete} />
      {toDelete && (
        <DeleteVersionDialog
          version={toDelete.version}
          count={toDelete.sources.length}
          days={limit?.trash_ttl_days}
          busy={deleting}
          error={deleteError}
          onConfirm={confirmDelete}
          onCancel={() => setToDelete(null)}
        />
      )}
    </section>
  );
}
