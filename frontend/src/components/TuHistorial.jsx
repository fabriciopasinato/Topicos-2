import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import Mensaje from "./Mensaje.jsx";

function plural(n, uno, varios) {
  return `${n} ${n === 1 ? uno : varios}`;
}

/** Lo que se usa para «Para vos»: conteos, ultimos eventos vistos y borrado. */
export default function TuHistorial() {
  const [historial, setHistorial] = useState(null);
  const [error, setError] = useState("");
  const [confirmando, setConfirmando] = useState(false);
  const [borrando, setBorrando] = useState(false);
  const [aviso, setAviso] = useState("");

  useEffect(() => {
    api("/api/descubrimiento/historial")
      .then(setHistorial)
      .catch((e) => setError(mensajeDeError(e, { 503: "No pudimos cargar tu historial. Probá más tarde." })));
  }, []);

  async function borrar() {
    setBorrando(true);
    setError("");
    try {
      await api("/api/descubrimiento/historial", { method: "DELETE" });
      setHistorial({ vistas: 0, busquedas: 0, ultimas_vistas: [], ultimas_busquedas: [] });
      setAviso("Borramos tu historial.");
    } catch (e) {
      setError(mensajeDeError(e, { 503: "No pudimos borrar tu historial. Probá más tarde." }));
    } finally {
      setBorrando(false);
      setConfirmando(false);
    }
  }

  return (
    <section aria-labelledby="titulo-historial" className="panel tarjeta historial">
      <h2 id="titulo-historial">Tu historial</h2>
      <p className="tenue">
        Lo usamos para recomendarte eventos en «Para vos». De tus búsquedas guardamos solo las categorías, los
        géneros y la localidad, nunca lo que escribiste.
      </p>
      <Mensaje>{error}</Mensaje>
      <Mensaje tipo="info">{aviso}</Mensaje>
      {!historial && !error && <p className="tenue">Cargando historial…</p>}
      {historial && (
        <>
          <p className="dato chico">
            {plural(historial.vistas, "evento visto", "eventos vistos")} ·{" "}
            {plural(historial.busquedas, "búsqueda", "búsquedas")}
          </p>
          {historial.ultimas_vistas.length > 0 && (
            <>
              <h3>Últimos eventos vistos</h3>
              <ul>
                {historial.ultimas_vistas.map((v) => (
                  <li key={v.evento_id}>
                    <Link to={`/eventos/${v.evento_id}`}>{v.nombre ?? `Evento ${v.evento_id}`}</Link>
                  </li>
                ))}
              </ul>
            </>
          )}
          {(historial.vistas > 0 || historial.busquedas > 0) &&
            (confirmando ? (
              <div className="acciones">
                <span>¿Borrar tus vistas y búsquedas? Tus compras anteriores también dejan de usarse para recomendarte.</span>
                <button type="button" className="peligro chico" onClick={borrar} disabled={borrando}>
                  Sí, borrar
                </button>
                <button type="button" className="secundario chico" onClick={() => setConfirmando(false)}>
                  Cancelar
                </button>
              </div>
            ) : (
              <div>
                <button type="button" className="secundario chico" onClick={() => setConfirmando(true)}>
                  Borrar mi historial
                </button>
              </div>
            ))}
        </>
      )}
    </section>
  );
}
