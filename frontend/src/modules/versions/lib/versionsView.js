// «Vacío» solo con las dos respuestas buenas (`null` = sin respuesta); con error no se espera más.
export const versionsView = ({ list, limit, error }) => ({
  empty: list?.length === 0 && limit !== null && !limit?.current,
  pending: !error && (list === null || (list.length === 0 && limit === null)),
});

// La respuesta de `game` solo se aplica si lo que se pinta sigue siendo ese juego.
export const forGame = (shown, game, patch) => (shown.game === game ? { ...shown, ...patch } : shown);
