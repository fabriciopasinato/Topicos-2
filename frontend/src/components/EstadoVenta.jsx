const ETIQUETAS = {
  agotado: { texto: "Agotado", clase: "error" },
  ultimas: { texto: "Últimas entradas", clase: "aviso" },
};

/** "Agotado" o "Últimas entradas"; nada si hay entradas disponibles. */
export default function EstadoVenta({ estado }) {
  const conf = ETIQUETAS[estado];
  return conf ? (
    <span className={`chip ${conf.clase} etiqueta etiqueta-${estado}`}>{conf.texto}</span>
  ) : null;
}
