import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import Mensaje from "../components/Mensaje.jsx";
import { formatearFecha } from "./Cartelera.jsx";

const ETIQUETA_DEVOLUCION = {
  pendiente: { texto: "Devolución pendiente", clase: "aviso" },
  aprobada: { texto: "Devolución aprobada", clase: "exito" },
  rechazada: { texto: "Devolución rechazada", clase: "error" },
};

const ETIQUETA_EVENTO = {
  cancelado: "Evento cancelado",
  finalizado: "Evento finalizado",
};

function puedeSolicitarDevolucion(ticket) {
  if (!ticket.orden_item_id) return false;
  if (ticket.evento_estado === "finalizado") return false;
  return !ticket.devolucion || ticket.devolucion.estado === "rechazada";
}

export default function Compras() {
  const [compras, setCompras] = useState(null);
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [itemActivo, setItemActivo] = useState(null);
  const [motivo, setMotivo] = useState("");
  const [enviando, setEnviando] = useState(false);

  const cargar = useCallback(async () => {
    try {
      const datos = await api("/api/ventas/compras");
      setCompras(datos);
    } catch (e) {
      setError(mensajeDeError(e));
    }
  }, []);

  useEffect(() => {
    cargar();
  }, [cargar]);

  async function enviarDevolucion(e) {
    e.preventDefault();
    if (!itemActivo) return;
    setEnviando(true);
    setError("");
    setAviso("");
    try {
      await api("/api/ventas/devoluciones", {
        method: "POST",
        body: { orden_item_id: itemActivo, motivo: motivo.trim() || null },
      });
      setItemActivo(null);
      setMotivo("");
      setAviso("Solicitud de devolución enviada.");
      await cargar();
    } catch (err) {
      setError(mensajeDeError(err));
    } finally {
      setEnviando(false);
    }
  }

  if (error && !compras) return <Mensaje>{error}</Mensaje>;
  if (!compras) return <p className="tenue">Cargando compras…</p>;

  return (
    <section className="pila-l">
      <div className="entre">
        <h1>Mis compras</h1>
        {compras.length > 0 && <span className="tenue chico dato">{compras.length} orden(es)</span>}
      </div>
      <Mensaje tipo="info">{aviso}</Mensaje>
      <Mensaje>{error}</Mensaje>
      {compras.length === 0 ? (
        <div className="vacio pila">
          <p>Todavía no compraste entradas.</p>
          <Link to="/" className="btn prim">
            Ver la cartelera
          </Link>
        </div>
      ) : (
        <ul className="lista">
          {compras.map((c) => (
            <li key={c.id} className="panel tarjeta pila">
              <div className="entre">
                <h2>Orden #{c.id}</h2>
                <p className="total dato">Total: ${c.total}</p>
              </div>
              <ul className="lista">
                {c.tickets.map((t) => {
                  const etiquetaEvento = ETIQUETA_EVENTO[t.evento_estado];
                  const dev = t.devolucion ? ETIQUETA_DEVOLUCION[t.devolucion.estado] : null;
                  const abierto = itemActivo === t.orden_item_id;
                  const anulada = t.devolucion?.estado === "aprobada" || t.evento_estado === "cancelado";
                  return (
                    <li key={t.orden_item_id ?? t.ticket_id} className="pila">
                      <div className={`entrada${anulada ? " anulada" : ""}`}>
                        <div className="cuerpo">
                          <div className="afiche a1 franja" aria-hidden="true">
                            <div className="franjas" />
                          </div>
                          <div className="datos-e">
                            <div className="entre">
                              <img
                                src="/marca/logo/tikquet-logo-horizontal-fondo-oscuro.svg"
                                alt=""
                                aria-hidden="true"
                                className="logo-entrada"
                              />
                              {etiquetaEvento && (
                                <span className={`chip ${t.evento_estado === "cancelado" ? "error" : "neutro"}`}>
                                  {etiquetaEvento}
                                </span>
                              )}
                            </div>
                            <div>
                              <span className="tipo-e">{t.fila ? "Asiento numerado" : "Entrada general"}</span>
                              <p className="dato">
                                {t.fila ? `Asiento ${t.fila}-${t.numero}` : "Entrada general"} · ${t.precio}
                              </p>
                              {t.evento_fecha_inicio && (
                                <p className="chico secundario">{formatearFecha(t.evento_fecha_inicio)}</p>
                              )}
                            </div>
                          </div>
                        </div>
                        <div className="corte" aria-hidden="true" />
                        <div className="talon">
                          <span className="chico tenue">Entrada</span>
                          <div className="codigo dato">Ticket #{t.ticket_id ?? t.orden_item_id}</div>
                          <div className="chico tenue dato">Orden #{c.id}</div>
                        </div>
                      </div>

                      {dev && (
                        <div className="devolucion">
                          <div>
                            <span className={`chip ${dev.clase}`}>{dev.texto}</span>{" "}
                            {t.devolucion?.nota_resolucion && (
                              <span className="tenue">({t.devolucion.nota_resolucion})</span>
                            )}
                          </div>
                        </div>
                      )}

                      {puedeSolicitarDevolucion(t) && !abierto && (
                        <div>
                          <button
                            type="button"
                            className="secundario chico"
                            onClick={() => {
                              setItemActivo(t.orden_item_id);
                              setMotivo("");
                              setError("");
                              setAviso("");
                            }}
                          >
                            Solicitar devolución
                          </button>
                        </div>
                      )}

                      {abierto && (
                        <form onSubmit={enviarDevolucion} className="form-dev pila">
                          <label>
                            <span>Motivo (opcional)</span>
                            <input
                              type="text"
                              maxLength={500}
                              value={motivo}
                              onChange={(e) => setMotivo(e.target.value)}
                              placeholder="Contanos el motivo"
                            />
                          </label>
                          <div className="acciones">
                            <button type="submit" className="btn prim chico" disabled={enviando}>
                              Confirmar devolución
                            </button>
                            <button
                              type="button"
                              className="secundario chico"
                              disabled={enviando}
                              onClick={() => {
                                setItemActivo(null);
                                setMotivo("");
                              }}
                            >
                              Cancelar
                            </button>
                          </div>
                        </form>
                      )}
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
