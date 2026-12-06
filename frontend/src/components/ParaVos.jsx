import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { useSesion } from "../auth/sesion.jsx";
import EstadoVenta from "./EstadoVenta.jsx";

/** Recomendaciones del cliente con sesion, arriba de la cartelera. Sin sesion de
 * cliente, sin senales, mientras carga o si falla, no se muestra nada: la cartelera
 * no se corre ni espera. */
export default function ParaVos() {
  const { usuario } = useSesion();
  const esCliente = usuario?.rol === "cliente";
  const [eventos, setEventos] = useState([]);

  useEffect(() => {
    let vigente = true;
    setEventos([]);
    if (!esCliente) return undefined;
    api("/api/descubrimiento/para-vos")
      .then((r) => vigente && setEventos(r.personalizado ? r.eventos : []))
      .catch(() => vigente && setEventos([]));
    return () => {
      vigente = false;
    };
  }, [esCliente, usuario?.id]);

  if (!esCliente || eventos.length === 0) return null;
  return (
    <section aria-labelledby="titulo-para-vos" className="para-vos">
      <h2 id="titulo-para-vos">Para vos</h2>
      <ul className="grilla-eventos">
        {eventos.map((e) => (
          <li key={e.evento_id} className="tarjeta">
            <h3>
              <Link to={`/eventos/${e.evento_id}`}>{e.nombre}</Link>
            </h3>
            <p className="tenue">
              {[e.tipo_nombre, e.localidad].filter(Boolean).join(" · ")} <EstadoVenta estado={e.estado_venta} />
            </p>
            <p className="motivo">{e.motivo}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
