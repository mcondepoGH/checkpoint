import React, { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { ApiError, onSessionLost } from '#src/shared/lib/api.js';
import { createSession } from '#src/app/lib/session.js';
import { getConfig } from '#src/shared/api/config.js';
import { getScheduler, getStatus } from '#src/shared/api/sync.js';
import { getNotifications } from '#src/shared/api/notifications.js';
import { storeOf } from '#src/shared/lib/storage.js';
import { getProfile } from '#src/shared/api/profile.js';
import { getSession, logout as apiLogout } from '#src/shared/api/session.js';
import { getUpdates } from '#src/shared/api/updates.js';
import AppIcon from '#src/shared/ui/AppIcon/AppIcon.jsx';
import { UpdateBadge, UpdateDialog } from '#src/modules/updates/index.js';
import { ProfileMenu } from '#src/modules/profile/index.js';
import { WatchSummary, useWatches, SyncPage as Sync } from '#src/modules/sync/index.js';
import { installedVersion, updatesApplicable } from '#src/shared/lib/updates.js';
import { PushPrompt, checkPushPrompt } from '#src/modules/notifications/index.js';
import { LoginPage as Login } from '#src/modules/auth/index.js';
import { errText, initDefaultLang, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import ErrorBoundary from '#src/shared/ui/ErrorBoundary/ErrorBoundary.jsx';
import Loading from '#src/shared/ui/Loading/Loading.jsx';
import { clearViewCache, prefetch } from '#src/shared/lib/viewCache.js';
import { BOOT_LOADING_MS, bootData, bounded, hadSession, isStale, markSession, screenOf } from '#src/app/lib/boot.js';
import { aheadRequests } from '#src/app/lib/ahead.js';
import { preloadViews } from '#src/app/lib/preload.js';
import { useTheme } from '#src/app/hooks/useTheme.js';

// Ajustes y Versiones se descargan aparte, al entrar en ellas (fuera de la carga inicial).
const loadSettings = () => import('#src/app/settings/SettingsPage.jsx');
const loadVersions = () => import('#src/modules/versions/index.js');
const loadLaunchers = () => import('#src/modules/launchers/index.js');
const Settings = lazy(loadSettings);
const Versions = lazy(() => loadVersions().then((m) => ({ default: m.VersionsPage })));

// Pestañas: el id es estable; las etiquetas (completa y corta, para móvil) son claves `app.tab.<id>.full|short`.
const TABS = ['sync', 'versions', 'settings'];
const NO_PROFILE = { name: '', photo: null };

export default function App() {
  const { t, locale } = useI18n(); // re-renderiza al cambiar de idioma
  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]); // lector de pantalla y traductor del navegador
  const [authed, setAuthed] = useState(null);
  const [entering, setEntering] = useState(false); // se viene del login: su formulario espera a que la app esté lista
  const [noLogin, setNoLogin] = useState(false); // hub sin usuario ni contraseña (solo 127.0.0.1): aviso en Configuración > General y sin «Salir»
  const [tab, setTab] = useState('sync');
  const [settingsSeen, setSettingsSeen] = useState(false); // Ajustes se monta en la primera visita y sigue montada (oculta) para conservar el borrador
  const [loaded, setLoaded] = useState(null); // null = config aún sin cargar: no se monta ninguna vista
  const [latest, setLatest] = useState(null); // última versión de config.yaml anunciada por el servidor (SSE)
  const [firstUse, setFirstUse] = useState(false); // sin dispositivos al entrar: Configuración abre en Biblioteca
  const [invite, setInvite] = useState(false); // ¿invitar a notificar? Lo decide el arranque, antes de pintar
  const [dirty, setDirty] = useState(false); // borrador de Configuración con cambios sin guardar
  const [error, setError] = useState(null); // error de la API (se traduce al pintar)
  const [updates, setUpdates] = useState(null); // estado de /api/updates; un fallo aquí nunca molesta
  const [showUpdate, setShowUpdate] = useState(false);
  const [profile, setProfile] = useState(NO_PROFILE); // nombre y foto (versión) del perfil; un fallo aquí nunca molesta
  const [theme, cycleTheme, effectiveTheme] = useTheme();
  if (tab === 'settings' && !settingsSeen) setSettingsSeen(true);
  const config = loaded?.config;
  const watch = useWatches(authed === true); // una sola consulta de vigilancia: cabecera y tarjetas de Sincronizar

  const [session] = useState(createSession);
  const signOut = useCallback(() => {
    session.end(); // lo que siga en vuelo ya no se aplica
    markSession(storeOf(window), false);
    setAuthed((a) => (a === null ? a : false)); // en el arranque decide la respuesta de /api/session, ya con el idioma
  }, [session]);
  useEffect(() => onSessionLost(signOut), [signOut]);

  const loadConfig = useCallback(
    async (first = false, read = getConfig, form = false) => {
      const live = session.live();
      try {
        const r = await read();
        if (!live()) return;
        const noDevices = first && Object.keys(r.config.devices).length === 0;
        if (noDevices) await loadSettings().catch(() => {}); // su trozo, antes de pintar
        if (!live()) return;
        setLoaded(r);
        setError(null);
        if (noDevices) {
          setTab('settings');
          setFirstUse(true);
        }
      } catch (e) {
        if (!live()) return;
        if (e instanceof ApiError && e.status === 401) signOut();
        else if (form && e.code === 'err.transport.timeout')
          throw e; // lo enseña el login, con su botón libre
        else setError(e);
      }
    },
    [session, signOut],
  );

  // Primera lectura al entrar: config y estado a la vez; el estado queda en la caché para Sincronizar.
  const start = useCallback(
    () =>
      bootData({
        getConfig: () => bounded(getConfig()),
        getStatus: () => prefetch('status', getStatus),
        getPrompt: checkPushPrompt,
        onPrompt: setInvite,
      }),
    [],
  );

  useEffect(() => {
    // El idioma por defecto del servidor se pide en paralelo y se espera antes de pintar (evita parpadeo es -> en).
    const pub = bounded(initDefaultLang()).catch(() => {}); // sin respuesta: el idioma que haya
    // Con marca de sesión los datos se piden a la vez que la sesión; si ya caducó, su 401 lleva al login.
    const early = hadSession(storeOf(window)) ? start() : null;
    early?.catch(() => {});
    bounded(getSession())
      .then(async (s) => {
        await pub;
        setAuthed(s.authenticated);
        setNoLogin(s.noLogin === true);
        if (s.authenticated) loadConfig(true, early ? () => early : start);
      })
      .catch(async () => {
        await pub;
        setAuthed(false);
      });
  }, [loadConfig, start]);

  useEffect(() => {
    if (authed !== null) markSession(storeOf(window), authed);
  }, [authed]);

  // El backend vigila config.yaml y avisa de cambios (también ediciones a mano).
  useEffect(() => {
    if (!authed) return undefined;
    const es = new EventSource('/api/config/events');
    es.addEventListener('config', (ev) => {
      try {
        setLatest(JSON.parse(ev.data).version);
      } catch {
        /* ignorar */
      }
    });
    es.onerror = () => {
      getSession()
        .then((s) => {
          if (!s.authenticated) {
            es.close();
            signOut();
          }
        })
        .catch(() => {});
    };
    return () => es.close();
  }, [authed, signOut]);

  // Comprobación de versión nueva: al entrar y cada 6 h (el backend cachea y no repite peticiones a GitHub).
  useEffect(() => {
    if (!authed) return undefined;
    let timer = null;
    const live = session.live();
    const check = () =>
      getUpdates()
        .then((r) => {
          if (!live()) return;
          setUpdates(r);
          if (r && r.aplicable === false && timer) {
            clearInterval(timer);
            timer = null;
          } // no aplica (Docker): sin más consultas
        })
        .catch(() => {});
    check();
    timer = setInterval(check, 6 * 3600 * 1000);
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [authed, session]);

  useEffect(() => {
    if (!authed) return;
    const live = session.live();
    getProfile()
      .then((p) => live() && setProfile(p))
      .catch(() => {});
  }, [authed, session]);

  const stale = isStale(latest, loaded);
  // Sin borrador pendiente se recarga solo; con borrador, Configuración avisa y no pisa nada.
  useEffect(() => {
    if (stale && !dirty) loadConfig();
  }, [stale, dirty, loadConfig]);

  // Sin sesión (salida o caducada) no queda ningún dato para el siguiente usuario.
  useEffect(() => {
    if (authed !== false) return;
    clearViewCache();
    setLoaded(null);
    setLatest(null);
    setError(null);
    setProfile(NO_PROFILE);
    setUpdates(null);
    setShowUpdate(false);
    setInvite(false);
  }, [authed]);

  // Con la app ya pintada, se adelantan los trozos de Ajustes y Versiones.
  const ready = loaded !== null;
  useEffect(() => {
    if (ready) preloadViews([loadSettings, loadVersions]);
  }, [ready]);
  // Y los datos de las vistas aún sin abrir (cada clave, solo si nadie la ha pedido).
  const games = loaded?.config.games;
  useEffect(() => {
    if (!games) return;
    const deps = { loadVersions, loadLaunchers, getScheduler, getNotifications };
    for (const [key, request] of aheadRequests(games, deps)) prefetch(key, request);
  }, [games]);

  const logout = async () => {
    try {
      await apiLogout();
    } catch {
      /* sin respuesta: se sale igualmente */
    } finally {
      signOut();
    }
  };

  const loadingFallback = <Loading />;
  const screen = screenOf({ authed, ready, error, entering });
  if (screen === 'blank') return <Loading className="center" delay={BOOT_LOADING_MS} />;
  if (screen === 'login') {
    return (
      <Login
        onDone={() => {
          setEntering(true);
          setAuthed(true);
          return loadConfig(true, start, true).catch((e) => {
            signOut();
            throw e;
          });
        }}
      />
    );
  }

  return (
    <div className="app">
      <header className="topbar">
        <strong className="brand">
          <AppIcon className="brand-logo" />
          <span className="brand-name">Checkpoint</span>
        </strong>
        <nav className="tabs" aria-label={t('app.sections')}>
          {TABS.map((id) => (
            <button
              key={id}
              className={tab === id ? 'tab active' : 'tab'}
              aria-current={tab === id ? 'page' : undefined}
              aria-label={t(`app.tab.${id}.full`)}
              onClick={() => setTab(id)}
            >
              <span className="full" aria-hidden="true">
                {t(`app.tab.${id}.full`)}
              </span>
              <span className="short" aria-hidden="true">
                {t(`app.tab.${id}.short`)}
              </span>
            </button>
          ))}
        </nav>
        <div className="spacer" />
        {config && <WatchSummary watch={watch} config={config} />}
        <UpdateBadge info={updates} onOpen={() => setShowUpdate(true)} />
        <ProfileMenu
          profile={profile}
          theme={theme}
          effectiveTheme={effectiveTheme}
          updates={updates}
          onUpdate={() => setShowUpdate(true)}
          onCycleTheme={cycleTheme}
          onLogout={logout}
          noLogin={noLogin}
          onPhoto={(photo) => setProfile((p) => ({ ...p, photo }))}
        />
      </header>
      <main className="content">
        <PushPrompt initial={invite} />
        {error && (
          <Alert variant="error" role="alert">
            {errText(error)}
          </Alert>
        )}
        {loaded === null ? (
          !error && <Loading />
        ) : (
          <>
            <div hidden={tab !== 'settings'}>
              {settingsSeen && (
                <ErrorBoundary version={installedVersion(updates)}>
                  <Suspense fallback={loadingFallback}>
                    <Settings
                      visible={tab === 'settings'}
                      loaded={loaded}
                      stale={stale && dirty}
                      configError={loaded.error}
                      runtime={loaded.runtime}
                      platform={loaded.platform}
                      onApplied={(r) => {
                        setLoaded((l) => ({ ...l, version: r.version, config: r.config, error: null }));
                        setLatest(r.version);
                      }}
                      onReload={() => loadConfig()}
                      onDirty={setDirty}
                      updates={updates}
                      noLogin={noLogin}
                      onUpdates={setUpdates}
                      firstUse={firstUse}
                    />
                  </Suspense>
                </ErrorBoundary>
              )}
            </div>
            <ErrorBoundary resetKey={tab} version={installedVersion(updates)}>
              {tab === 'sync' && <Sync config={config} watch={watch} onGoSettings={() => setTab('settings')} />}
              {tab === 'versions' && (
                <Suspense fallback={loadingFallback}>
                  <Versions config={config} onGoSettings={() => setTab('settings')} />
                </Suspense>
              )}
            </ErrorBoundary>
          </>
        )}
      </main>
      {installedVersion(updates) && <footer className="app-footer muted">Checkpoint {installedVersion(updates)}</footer>}
      {showUpdate && updatesApplicable(updates) && <UpdateDialog info={updates} onClose={() => setShowUpdate(false)} />}
    </div>
  );
}
