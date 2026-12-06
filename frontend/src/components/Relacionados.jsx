import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { MarcoEvento } from "./AficheEvento.jsx";
import EstadoVenta from "./EstadoVenta.jsx";

/** Eventos parecidos. Carga aparte del detalle: si falla o no hay, no se muestra nada. */
export default function Relacionados({ eventoId }) {
  const [eventos, setEventos] = useState([]);

  useEffect(() => {
    let vigente = true;
    setEventos([]);
    api(`/api/descubrimiento/eventos/${eventoId}/relacionados`)
      .then((lista) => vigente && setEventos(lista))
      .catch(() => vigente && setEventos([]));
    return () => {
      vigente = false;
    };
  }, [eventoId]);

  if (eventos.length === 0) return null;
  return (
    <section aria-labelledby="titulo-relacionados" className="relacionados">
      <h2 id="titulo-relacionados">Relacionados</h2>
      <ul className="grilla-eventos">
        {eventos.map((e) => (
          <li key={e.evento_id} className="tarjeta tarjeta-evento">
            <MarcoEvento tipo={e.tipo} etiqueta={e.tipo_nombre} fecha={e.fecha} />
            <div className="info">
              <h3>
                <Link to={`/eventos/${e.evento_id}`}>{e.nombre}</Link>
              </h3>
              <p className="lugar tenue">{[e.tipo_nombre, e.localidad].filter(Boolean).join(" · ")}</p>
              <div className="pie">
                <EstadoVenta estado={e.estado_venta} />
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
