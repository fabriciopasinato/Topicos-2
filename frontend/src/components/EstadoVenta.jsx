const ETIQUETAS = { agotado: "Agotado", ultimas: "Últimas entradas" };

/** "Agotado" o "Últimas entradas"; nada si hay entradas disponibles. */
export default function EstadoVenta({ estado }) {
  const texto = ETIQUETAS[estado];
  return texto ? <span className={`etiqueta etiqueta-${estado}`}>{texto}</span> : null;
}
