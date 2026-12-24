// Bloquea un control sin `disabled`, que le quitaría el foco: aria-disabled y manejadores que no hacen nada.
export const blockable = (off, handlers) => ({
  'aria-disabled': off || undefined,
  ...Object.fromEntries(Object.entries(handlers).map(([name, fn]) => [name, (e) => !off && fn(e)])),
});
