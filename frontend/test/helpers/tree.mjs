// Recorre un árbol de elementos de React sin DOM, para llamar a sus onClick, onChange o ref en las pruebas.
export function findAll(node, match, out = []) {
  if (Array.isArray(node)) node.forEach((n) => findAll(n, match, out));
  else if (node && typeof node === 'object') {
    if (match(node)) out.push(node);
    const kids = node.props?.children;
    // Field pasa los props del control a una función hija: se llama para ver lo que pinta.
    findAll(typeof kids === 'function' ? kids({ id: 'campo' }) : kids, match, out);
  }
  return out;
}
// Botón (o cualquier elemento) cuyo contenido es exactamente ese texto.
export const byText = (tree, text) => findAll(tree, (n) => n.props?.children === text && typeof n.type !== 'string')[0];
