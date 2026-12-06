import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, mensajeDeError } from "../../api/client.js";
import Mensaje from "../../components/Mensaje.jsx";
import { formatearFecha } from "../Cartelera.jsx";
import { NOMBRE_ESTADO, textoPendiente } from "./comun.js";

const CLASE_ESTADO = {
  publicado: "exito",
  cancelado: "error",
  borrador: "neutro",
  finalizado: "neutro",
};

export default function MisEventos() {
  const [eventos, setEventos] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/eventos/mios").then(setEventos).catch((e) => setError(mensajeDeError(e)));
  }, []);

  if (error) return <Mensaje>{error}</Mensaje>;
  if (!eventos) return <p className="tenue">Cargando tus eventos…</p>;

  return (
    <section className="pila-l">
      <div className="entre">
        <h1>Mis eventos</h1>
        <Link to="/owner/eventos/nuevo" className="btn prim">
          Crear evento
        </Link>
      </div>
      {eventos.length === 0 ? (
        <div className="vacio">
          <p>Todavía no creaste eventos.</p>
        </div>
      ) : (
        <ul className="lista">
          {eventos.map((e) => (
            <li key={e.id} className="panel tarjeta pila">
              <div className="entre">
                <h2>
                  <Link to={`/owner/eventos/${e.id}`}>{e.nombre}</Link>{" "}
                  <span className={`chip estado ${CLASE_ESTADO[e.estado] ?? "neutro"}`}>
                    {NOMBRE_ESTADO[e.estado] ?? e.estado}
                  </span>
                </h2>
              </div>
              <p className="tenue chico">
                {formatearFecha(e.fecha)} · {e.recinto.nombre}
              </p>
              {e.operaciones_pendientes.map((op, i) => (
                <Mensaje key={i} tipo="info">
                  {textoPendiente(op)}
                </Mensaje>
              ))}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
