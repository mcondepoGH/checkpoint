// Fallo al lanzar una sincronización: se muestra el error y se libera el diálogo de conflicto (`resolving`).
export const onRunError =
  ({ setError, setResolving }) =>
  (e) => {
    setError(e);
    setResolving(false);
  };
