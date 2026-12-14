const CLASES_TIPO = {
  recital: "a1",
  teatro: "a2",
  deporte: "a3",
  festival: "a4",
  conferencia: "a5",
};

const MESES = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"];

export function claseAfiche(tipo) {
  return CLASES_TIPO[tipo] ?? "";
}

/** Composición geométrica con la paleta Tik-quet según la categoría del evento. */
export default function AficheEvento({ tipo, etiqueta, gris = false }) {
  const clase = claseAfiche(tipo);
  return (
    <div
      className={`afiche${clase ? ` ${clase}` : ""}${gris ? " gris" : ""}`}
      aria-hidden="true"
    >
      <div className="franjas" />
      {etiqueta && <span className="chip">{etiqueta}</span>}
    </div>
  );
}

/** Marco de tarjeta con afiche y bloque de fecha en esquina inferior derecha. */
export function MarcoEvento({ tipo, etiqueta, fecha, gris = false }) {
  const d = fecha ? new Date(fecha) : null;
  const fechaValida = d && !Number.isNaN(d.getTime());
  return (
    <div className="marco">
      <AficheEvento tipo={tipo} etiqueta={etiqueta} gris={gris} />
      {fechaValida && (
        <div className="fecha" aria-hidden="true">
          {String(d.getDate()).padStart(2, "0")}
          <small>{MESES[d.getMonth()]}</small>
        </div>
      )}
    </div>
  );
}
