// Teclado del selector de dispositivo (función pura). Devuelve la acción a hacer:
// { type: 'open' | 'move' | 'pick' | 'close' | 'none', active?, focus?, prevent? }.
// Cerrado: Enter, Espacio y flechas abren. Abierto: flechas y Home/End mueven (sin dar la vuelta), Enter/Espacio eligen,
// Esc cierra y devuelve el foco al botón, Tab cierra y deja seguir el foco.
export function deviceKeyAction(key, { open, active, count }) {
  if (!open) return ['Enter', ' ', 'ArrowDown', 'ArrowUp'].includes(key) ? { type: 'open', prevent: true } : { type: 'none' };
  switch (key) {
    case 'ArrowDown':
      return { type: 'move', active: Math.min(count - 1, active + 1), prevent: true };
    case 'ArrowUp':
      return { type: 'move', active: Math.max(0, active - 1), prevent: true };
    case 'Home':
      return { type: 'move', active: 0, prevent: true };
    case 'End':
      return { type: 'move', active: count - 1, prevent: true };
    case 'Enter':
    case ' ':
      return { type: 'pick', active, prevent: true };
    case 'Escape':
      return { type: 'close', focus: true, prevent: true };
    case 'Tab':
      return { type: 'close', focus: false, prevent: false };
    default:
      return { type: 'none' };
  }
}
