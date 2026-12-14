import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import { QrAmpliado, QrCodigo, textoDeCuenta, useCodigosDeAcceso } from "../components/CodigoQr.jsx";
import Mensaje from "../components/Mensaje.jsx";
import { formatearFecha } from "./Cartelera.jsx";

const ETIQUETA_DEVOLUCION = {
  pendiente: { texto: "Devolución pendiente", clase: "aviso" },
  aprobada: { texto: "Devolución aprobada", clase: "exito" },
  rechazada: { texto: "Devolución rechazada", clase: "error" },
};

function puedeSolicitarDevolucion(ticket) {
  if (!ticket.orden_item_id) return false;
  if (ticket.evento_estado === "finalizado") return false;
  return !ticket.devolucion || ticket.devolucion.estado === "rechazada";
}

/** Nombre, recinto y sector · zona de la entrada, segun el detalle de eventos. */
function estaAnulada(ticket) {
  return ticket.devolucion?.estado === "aprobada" || ticket.evento_estado === "cancelado";
}

function datosDelEvento(evento, zonaId) {
  if (!evento) return null;
  const { recinto } = evento;
  const lugar = recinto?.localidad ? `${recinto.nombre} · ${recinto.localidad}` : recinto?.nombre;
  for (const sector of evento.sectores ?? []) {
    const zona = sector.zonas.find((z) => z.id === zonaId);
    if (zona) return { nombre: evento.nombre, lugar, zona: `${sector.nombre} · ${zona.nombre}` };
  }
  return { nombre: evento.nombre, lugar, zona: null };
}

export default function Compras() {
  const [compras, setCompras] = useState(null);
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [itemActivo, setItemActivo] = useState(null);
  const [motivo, setMotivo] = useState("");
  const [enviando, setEnviando] = useState(false);
  // evento_id -> detalle, o null si eventos no lo devolvio.
  const [eventos, setEventos] = useState({});
  const eventosPedidos = useRef(new Set());
  const qr = useCodigosDeAcceso(compras?.length > 0);
  const contenidoQrDe = (ticket) => (ticket && !estaAnulada(ticket) ? qr.codigos[ticket.orden_item_id] : undefined);
  const [qrAbierto, setQrAbierto] = useState(null);
  const botonesQr = useRef({});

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

  useEffect(() => {
    if (!compras) return;
    const nuevos = [...new Set(compras.flatMap((c) => c.tickets.map((t) => t.evento_id)))].filter(
      (id) => !eventosPedidos.current.has(id),
    );
    if (nuevos.length === 0) return;
    nuevos.forEach((id) => eventosPedidos.current.add(id));
    Promise.allSettled(nuevos.map((id) => api(`/api/eventos/${id}`))).then((resultados) => {
      setEventos((previos) => {
        const siguientes = { ...previos };
        resultados.forEach((r, i) => {
          siguientes[nuevos[i]] = r.status === "fulfilled" ? r.value : null;
        });
        return siguientes;
      });
    });
  }, [compras]);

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

  function cerrarQr() {
    const id = qrAbierto?.ordenItemId;
    setQrAbierto(null);
    botonesQr.current[id]?.focus();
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
      {qr.error && Object.keys(qr.codigos).length === 0 && (
        <div className="aviso-qr" role="status">
          <span>No pudimos cargar el QR</span>
          <button type="button" className="secundario chico" onClick={qr.reintentar}>
            Reintentar
          </button>
        </div>
      )}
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
                  const dev = t.devolucion ? ETIQUETA_DEVOLUCION[t.devolucion.estado] : null;
                  const abierto = itemActivo === t.orden_item_id;
                  const anulada = estaAnulada(t);
                  const datos = datosDelEvento(eventos[t.evento_id], t.zona_id);
                  const nombreEvento = datos?.nombre ?? `Evento #${t.evento_id}`;
                  const acceso = t.fila ? `Asiento ${t.fila}-${t.numero}` : "Entrada general";
                  const contenidoQr = contenidoQrDe(t);
                  return (
                    <li key={t.orden_item_id ?? t.ticket_id} className="pila" data-testid="entrada">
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
                            </div>
                            <div>
                              <span className="tipo-e">{t.fila ? "Asiento numerado" : "Entrada general"}</span>
                              <h3 className="evento-e">{nombreEvento}</h3>
                              {datos?.lugar && <p className="chico lugar-e">{datos.lugar}</p>}
                              {datos?.zona && <p className="chico lugar-e">{datos.zona}</p>}
                              <p className="dato">
                                {acceso} · ${t.precio}
                              </p>
                              {t.evento_fecha_inicio && (
                                <p className="chico secundario">{formatearFecha(t.evento_fecha_inicio)}</p>
                              )}
                            </div>
                          </div>
                        </div>
                        <div className="corte" aria-hidden="true" />
                        <div className="talon">
                          {contenidoQr ? (
                            <>
                              <button
                                type="button"
                                className="qr-boton"
                                ref={(el) => {
                                  botonesQr.current[t.orden_item_id] = el;
                                }}
                                aria-label={`Ampliar QR de la entrada ${acceso} de ${nombreEvento}`}
                                onClick={() =>
                                  setQrAbierto({ ordenItemId: t.orden_item_id, nombre: nombreEvento, acceso })
                                }
                              >
                                <QrCodigo
                                  contenido={contenidoQr}
                                  titulo={`QR de la entrada ${acceso} de ${nombreEvento}`}
                                  tamanio={104}
                                />
                              </button>
                              <span className="chico tenue dato">{textoDeCuenta(qr.segundos)}</span>
                            </>
                          ) : (
                            <span className="chico tenue">Entrada</span>
                          )}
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
      {qrAbierto && (
        <QrAmpliado
          entrada={qrAbierto}
          contenido={contenidoQrDe(compras.flatMap((c) => c.tickets).find((t) => t.orden_item_id === qrAbierto.ordenItemId))}
          segundos={qr.segundos}
          alCerrar={cerrarQr}
        />
      )}
    </section>
  );
}
