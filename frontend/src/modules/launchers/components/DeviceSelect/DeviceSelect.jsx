import React, { useEffect, useRef, useState } from 'react';
import Badge from '#src/shared/ui/Badge/Badge.jsx';
import Icon from '#src/shared/ui/Icon/Icon.jsx';
import { deviceKeyAction } from '#src/modules/launchers/lib/deviceSelectKeys.js';
import './_device-select.scss';

// Selector de dispositivo: botón con el nombre a la izquierda y la etiqueta (tipo de dispositivo) a la derecha, y una lista
// `listbox` cuyas opciones llevan también nombre + etiqueta. Se etiqueta con el `<label htmlFor={id}>` de un Field.
// `options`: [{ value, label, tag }]. `onChange(value)`. `open` inicial solo se usa para pintarlo abierto en pruebas.
// Teclado (deviceSelectKeys.js): Enter/Espacio/flechas abren; flechas, Inicio y Fin mueven; Enter/Espacio eligen; Esc cierra y
// devuelve el foco al botón; Tab cierra. Un clic fuera cierra. El foco pasa a la lista mientras está abierta (aria-activedescendant).
export default function DeviceSelect({
  id,
  options,
  value,
  onChange,
  open: initialOpen = false,
  'aria-describedby': describedBy,
  ...rest
}) {
  const selected = Math.max(
    0,
    options.findIndex((o) => o.value === value),
  );
  const [open, setOpen] = useState(initialOpen);
  const [active, setActive] = useState(selected);
  const root = useRef(null);
  const button = useRef(null);
  const list = useRef(null);
  const listId = `${id}-list`;
  const valId = `${id}-value`;
  const current = options[selected];

  const close = (focus) => {
    setOpen(false);
    if (focus) button.current?.focus();
  };
  const openList = () => {
    setActive(selected);
    setOpen(true);
  };
  const pick = (i) => {
    if (options[i] && options[i].value !== value) onChange(options[i].value);
    close(true);
  };

  // Abierta: el foco va a la lista y la opción activa se mantiene a la vista.
  useEffect(() => {
    if (!open) return;
    list.current?.focus({ preventScroll: true });
    document.getElementById(`${id}-opt-${active}`)?.scrollIntoView?.({ block: 'nearest' });
  }, [open, active, id]);

  // Clic o toque fuera: cierra sin mover el foco.
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => {
      if (root.current && !root.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('pointerdown', away);
    return () => document.removeEventListener('pointerdown', away);
  }, [open]);

  const onKey = (e) => {
    const a = deviceKeyAction(e.key, { open, active, count: options.length });
    if (a.type === 'none') return;
    if (a.prevent) e.preventDefault();
    if (a.type === 'open') openList();
    else if (a.type === 'move') setActive(a.active);
    else if (a.type === 'pick') pick(a.active);
    else close(a.focus);
  };

  return (
    <div className="device-select" ref={root}>
      <button
        {...rest}
        ref={button}
        id={id}
        type="button"
        className="device-select-btn"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-describedby={[describedBy, valId].filter(Boolean).join(' ')}
        onClick={() => (open ? close(false) : openList())}
        onKeyDown={onKey}
      >
        <span id={valId} className="device-select-value">
          <span className="device-select-name">{current?.label}</span>
          {current?.tag && <Badge>{current.tag}</Badge>}
        </span>
        <Icon name="chevron" />
      </button>
      {open && (
        <ul
          ref={list}
          id={listId}
          role="listbox"
          tabIndex={-1}
          aria-labelledby={id}
          aria-activedescendant={`${id}-opt-${active}`}
          className="device-select-list"
          onKeyDown={onKey}
        >
          {options.map((o, i) => (
            <li
              key={o.value}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === selected}
              className={'device-select-opt' + (i === active ? ' active' : '')}
              onClick={() => pick(i)}
              onKeyDown={onKey}
              onMouseMove={() => i !== active && setActive(i)}
            >
              <span className="device-select-name">{o.label}</span>
              {o.tag && <Badge>{o.tag}</Badge>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
