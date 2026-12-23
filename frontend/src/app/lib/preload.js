// Adelanta en segundo plano los trozos diferidos. Un fallo no molesta: al entrar en la vista se vuelve a intentar.
export const preloadViews = (loaders) => Promise.allSettled(loaders.map(async (load) => load()));
