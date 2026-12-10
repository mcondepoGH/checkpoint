import React, { useRef, useState } from 'react';
import EmptyState from '#src/shared/ui/EmptyState/EmptyState.jsx';
import DeviceCard from '#src/modules/library/components/DeviceCard/DeviceCard.jsx';
import GameCard from '#src/modules/library/components/GameCard/GameCard.jsx';
import AddDeviceDialog from '#src/modules/library/components/AddDeviceDialog/AddDeviceDialog.jsx';
import PairingRequests from '#src/modules/library/components/PairingRequests/PairingRequests.jsx';
import SteamSuggestions from '#src/modules/library/components/SteamSuggestions/SteamSuggestions.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import RemoveDialog from '#src/shared/ui/RemoveDialog/RemoveDialog.jsx';
import { blankDevice, blankGame, canOfferLocal, deviceId, idOf, nameOf, renamed } from '#src/shared/lib/draft.js';
import { useI18n } from '#src/shared/hooks/useI18n.js';
import './_library-panel.scss';

// Dispositivos y juegos de la Biblioteca (sin la barra de guardar, que es de la pantalla de Ajustes). `dirty` indica cambios
// sin guardar: las solicitudes de vinculación y las sugerencias de Steam lo usan para no pisar el borrador.
export default function LibraryPanel({
  draft,
  setDraft,
  patch,
  local,
  devErrs,
  gameErrs,
  runtime,
  platform,
  tests,
  onTest,
  onDelDevice,
  onTrashMark = () => {},
  listVersions = async () => [], // lo inyecta la pantalla (un módulo no importa a otro)
  dirty,
  active = true,
  onReload = () => {},
}) {
  const { t } = useI18n();
  const [removing, setRemoving] = useState(null); // {game, count}: count null si no se pudo listar
  const [adding, setAdding] = useState(false);
  const checking = useRef(false);
  const removeGame = (g) => setDraft((d) => ({ ...d, games: d.games.filter((x) => x.key !== g.key) }));
  // Un juego con checkpoints pregunta qué hacer con ellos (la decisión se aplica al guardar); sin ellos (o sin guardar aún) se quita sin preguntar.
  const askRemove = async (g) => {
    if (!g.id) return removeGame(g);
    if (checking.current || removing) return; // ya hay una consulta o un popup en curso
    checking.current = true;
    let count = null;
    try {
      count = (await listVersions(g.id)).length;
    } catch {
      /* sin número: el popup sale igual para no perder la opción */
    } finally {
      checking.current = false;
    }
    if (count === 0) removeGame(g);
    else setRemoving({ game: g, count });
  };
  const noNamed = draft.devices.filter((d) => d.name).length < 1;
  return (
    <>
      <div className="cfg-section">
        <div className="row between section-head">
          <h3>{t('settings.devices')}</h3>
          <Button onClick={() => setAdding(true)}>{t('settings.addDevice')}</Button>
        </div>
        <PairingRequests active={active} dirty={dirty} onReload={onReload} />
        <SteamSuggestions active={active} dirty={dirty} onReload={onReload} />
        <div className="grid">
          {draft.devices.map((d) => (
            <DeviceCard
              key={d.key}
              dev={d}
              errors={devErrs(d)}
              localError={local[d.key]}
              localFlagError={local[`local-${d.key}`]}
              canLocal={canOfferLocal(draft, runtime, d.key)}
              runtime={runtime}
              platform={platform}
              test={tests[d.key]}
              idText={idOf(d, 'dispositivo')}
              renamed={renamed(d)}
              onChange={(p) => patch('devices', d.key, p)}
              onTest={() => onTest(d)}
              onRemove={() => onDelDevice(d)}
            />
          ))}
        </div>
        {draft.devices.length === 0 && (
          <EmptyState
            icon="💻"
            title={t('settings.noDevices.title')}
            text={t('settings.noDevices.text')}
            action={
              <Button variant="primary" onClick={() => setAdding(true)}>
                {t('settings.addDevice')}
              </Button>
            }
          />
        )}
      </div>

      <div className="cfg-section">
        <div className="row between section-head">
          <h3>{t('settings.games')}</h3>
          <Button disabled={noNamed} onClick={() => setDraft((d) => ({ ...d, games: [...d.games, blankGame()] }))}>
            {t('settings.addGame')}
          </Button>
        </div>
        {noNamed && <p className="muted">{t('settings.needOne')}</p>}
        <div className="grid">
          {draft.games.map((g) => (
            <GameCard
              key={g.key}
              game={g}
              devices={draft.devices}
              errors={gameErrs(g)}
              localError={local[g.key]}
              keepError={local[`keep-${g.key}`]}
              steamError={local[`steam-${g.key}`]}
              steamErrorA={local[`steam-${g.key}-A`]}
              steamErrorB={local[`steam-${g.key}-B`]}
              globalMax={draft.maxVersions}
              nameA={nameOf(draft, g.a)}
              nameB={nameOf(draft, g.b)}
              idA={deviceId(draft, g.a)}
              idB={deviceId(draft, g.b)}
              idText={idOf(g, 'juego')}
              renamed={renamed(g)}
              onChange={(p) => patch('games', g.key, p)}
              onRemove={() => askRemove(g)}
            />
          ))}
        </div>
      </div>
      {adding && (
        <AddDeviceDialog
          dirty={dirty}
          onReload={onReload}
          onClose={() => setAdding(false)}
          onManual={() => setDraft((d) => ({ ...d, devices: [...d.devices, blankDevice()] }))}
        />
      )}
      {removing && (
        <RemoveDialog
          title={t('removeDialog.titleGame', { game: removing.game.name || t('common.unnamed') })}
          count={removing.count}
          onCancel={() => setRemoving(null)}
          onKeep={() => {
            removeGame(removing.game);
            setRemoving(null);
          }}
          onTrash={() => {
            onTrashMark('games', removing.game.id);
            removeGame(removing.game);
            setRemoving(null);
          }}
        />
      )}
    </>
  );
}
