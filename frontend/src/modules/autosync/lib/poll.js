// Sondeo: si aún no hay dato (falló la carga), rellena los campos; después solo refresca el estado, sin pisar la edición.
export const applyPoll = (filled, data, fill, refresh) => (filled ? refresh : fill)(data);

// ¿Hay cambios sin guardar respecto a lo último conocido del servidor?
export const isEdited = ({ enabled, hours, runOnStart, onConflict, saved }) =>
  !!saved &&
  (enabled !== saved.enabled ||
    Number(hours) !== saved.interval_hours ||
    runOnStart !== saved.run_on_start ||
    onConflict !== (saved.on_conflict || 'skip'));

// Carga inicial: el formulario se mira al llegar la respuesta, no al pedirla.
export const applyLoad = async (request, form, fill, refresh) => {
  const data = await request;
  applyPoll(isEdited(form()), data, fill, refresh);
};
