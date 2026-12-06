import { useCallback, useEffect, useRef, useState } from "react";
import { api, mensajeDeError } from "../api/client.js";
import Mensaje from "../components/Mensaje.jsx";
import { formatearFecha } from "./Cartelera.jsx";

const CLASE_ESTADO = {
  pendiente: "aviso",
  aprobada: "exito",
  rechazada: "error",
};

export default function AdminDevoluciones() {
  const [estado, setEstado] = useState("pendiente");
  const [devoluciones, setDevoluciones] = useState(null);
  const [notas, setNotas] = useState({});
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [procesando, setProcesando] = useState(() => new Set());

  const estadoRef = useRef(estado);
  estadoRef.current = estado;
  const reqIdRef = useRef(0);
  const montadoRef = useRef(true);
  const enCursoRef = useRef(new Set());

  useEffect(() => {
    montadoRef.current = true;
    return () => {
      montadoRef.current = false;
    };
  }, []);

  const cargar = useCallback(async (filtro) => {
    const estadoActual = filtro !== undefined ? filtro : estadoRef.current;
    const reqId = ++reqIdRef.current;
    setError("");
    try {
      const qs = estadoActual ? `?estado=${encodeURIComponent(estadoActual)}` : "";
      const datos = await api(`/api/ventas/devoluciones${qs}`);
      if (montadoRef.current && reqId === reqIdRef.current) {
        setDevoluciones(datos);
      }
    } catch (e) {
      if (montadoRef.current && reqId === reqIdRef.current) {
        setError(mensajeDeError(e));
      }
    }
  }, []);

  useEffect(() => {
    cargar(estado);
  }, [estado, cargar]);

  async function resolver(id, accion) {
    if (enCursoRef.current.has(id)) return;
    enCursoRef.current.add(id);
    setProcesando(new Set(enCursoRef.current));
    setError("");
    setAviso("");
    try {
      const nota = (notas[id] ?? "").trim() || null;
      await api(`/api/ventas/devoluciones/${id}/${accion}`, {
        method: "POST",
        body: { nota },
      });
      if (!montadoRef.current) return;
      setNotas((prev) => {
        const copia = { ...prev };
        delete copia[id];
        return copia;
      });
      setAviso(accion === "aprobar" ? `Devolución #${id} aprobada.` : `Devolución #${id} rechazada.`);
      await cargar();
    } catch (e) {
      if (montadoRef.current) {
        setError(mensajeDeError(e));
      }
    } finally {
      enCursoRef.current.delete(id);
      if (montadoRef.current) {
        setProcesando(new Set(enCursoRef.current));
      }
    }
  }

  return (
    <section className="pila-l">
      <div className="entre">
        <h1>Gestión de devoluciones</h1>
        <label className="angosta" style={{ margin: 0 }}>
          <span>Filtrar por estado</span>
          <select value={estado} onChange={(e) => setEstado(e.target.value)}>
            <option value="pendiente">Pendientes</option>
            <option value="aprobada">Aprobadas</option>
            <option value="rechazada">Rechazadas</option>
            <option value="">Todas</option>
          </select>
        </label>
      </div>

      <Mensaje tipo="info">{aviso}</Mensaje>
      <Mensaje>{error}</Mensaje>

      {!devoluciones ? (
        <p className="tenue">Cargando devoluciones…</p>
      ) : devoluciones.length === 0 ? (
        <div className="vacio">
          <p>No hay solicitudes de devolución para el filtro seleccionado.</p>
        </div>
      ) : (
        <ul className="lista">
          {devoluciones.map((d) => (
            <li key={d.id} className="panel tarjeta pila">
              <div className="entre">
                <h2>
                  Solicitud #{d.id} · {d.estado}
                </h2>
                <span className={`chip ${CLASE_ESTADO[d.estado] ?? "neutro"}`} aria-hidden="true">
                  {d.estado}
                </span>
              </div>
              <p className="dato">
                {d.fila ? `Asiento ${d.fila}-${d.numero}` : "Entrada general"} · ${d.precio} · Zona #{d.zona_id}
              </p>
              <p className="tenue chico">
                Orden #{d.orden_id} · Evento #{d.evento_id} · Cliente #{d.user_id}
                {d.evento_fecha_inicio && ` · ${formatearFecha(d.evento_fecha_inicio)}`}
              </p>
              {d.evento_cancelado && (
                <p>
                  <strong className="chip error">Evento cancelado</strong>
                </p>
              )}
              {d.motivo && <p>Motivo del cliente: {d.motivo}</p>}
              {d.nota_resolucion && <p className="tenue">Nota de resolución: {d.nota_resolucion}</p>}
              {d.estado === "pendiente" && (
                <div className="pila">
                  <label>
                    <span>Nota de resolución (opcional)</span>
                    <input
                      type="text"
                      maxLength={500}
                      value={notas[d.id] ?? ""}
                      onChange={(e) => setNotas((prev) => ({ ...prev, [d.id]: e.target.value }))}
                      placeholder="Observaciones para el cliente"
                    />
                  </label>
                  <div className="acciones">
                    <button
                      type="button"
                      className="btn prim chico"
                      disabled={procesando.has(d.id)}
                      onClick={() => resolver(d.id, "aprobar")}
                    >
                      Aprobar
                    </button>
                    <button
                      type="button"
                      className="peligro chico"
                      disabled={procesando.has(d.id)}
                      onClick={() => resolver(d.id, "rechazar")}
                    >
                      Rechazar
                    </button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
