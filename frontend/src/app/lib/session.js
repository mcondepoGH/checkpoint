// Lo pedido en una sesión no se aplica tras salir de ella: `live()` antes de pedir y la función devuelta al responder.
export const createSession = () => {
  let turn = 0;
  return {
    live: () => {
      const mine = turn;
      return () => mine === turn;
    },
    end: () => turn++,
  };
};
