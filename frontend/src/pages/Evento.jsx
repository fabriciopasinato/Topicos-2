import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import AficheEvento from "../components/AficheEvento.jsx";
import Mensaje from "../components/Mensaje.jsx";
import Relacionados from "../components/Relacionados.jsx";
import { useSesion } from "../auth/sesion.jsx";
import { Clasificacion, formatearFecha } from "./Cartelera.jsx";

const AVISO_NO_A_LA_VENTA = {
  cancelado: "Este evento fue cancelado.",
  finalizado: "Este evento ya comenzó: la venta está cerrada.",
};

const MESES = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"];

function nuevaClave() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

/** Une la definición (eventos) con la disponibilidad (ventas) por zona_id. */
function unirZonas(evento, disponibilidad) {
  const porZona = Object.fromEntries(disponibilidad.zonas.map((z) => [z.zona_id, z]));
  return evento.sectores.flatMap((s) =>
    s.zonas.map((z) => ({
      ...z,
      sector: s.nombre,
      disp: porZona[z.id] ?? { disponibles: 0, asientos: [] },
    })),
  );
}

function MapaDeAsientos({ zona, seleccion, alternar }) {
  const filas = useMemo(() => {
    const agrupado = {};
    for (const a of zona.disp.asientos) (agrupado[a.fila] ??= []).push(a);
    return Object.entries(agrupado);
  }, [zona]);

  return (
    <div className="pila">
      <div className="escenario" aria-hidden="true">
        Escenario
      </div>
      <div className="mapa" aria-label={`Asientos de ${zona.nombre}`}>
        {filas.map(([fila, asientos]) => (
          <div key={fila} className="fila">
            <span className="nombre-fila">{fila}</span>
            {asientos.map((a) => {
              const elegido = seleccion.has(a.ticket_id);
              return (
                <button
                  key={a.ticket_id}
                  type="button"
                  className={`asiento ${elegido ? "elegido" : ""}`}
                  disabled={!a.disponible}
                  aria-pressed={elegido}
                  aria-label={`Asiento ${a.fila}-${a.numero}${a.disponible ? "" : " no disponible"}`}
                  onClick={() => alternar(a.ticket_id)}
                >
                  {a.numero}
                </button>
              );
            })}
          </div>
        ))}
      </div>
      <div className="leyenda" aria-hidden="true">
        <span>
          <i className="asiento-muestra" /> Libre
        </span>
        <span>
          <i className="asiento-muestra elegido" /> Elegido
        </span>
        <span>
          <i className="asiento-muestra ocupado" /> Ocupado
        </span>
      </div>
    </div>
  );
}

export default function Evento() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { usuario } = useSesion();
  const [evento, setEvento] = useState(null);
  const [zonas, setZonas] = useState([]);
  const [asientos, setAsientos] = useState(new Set());
  const [cantidades, setCantidades] = useState({});
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [tipos, setTipos] = useState([]);
  // Una clave por intento de reserva: se reutiliza en los reintentos y se
  // renueva cuando cambia la selección.
  const clave = useRef(nuevaClave());

  const cargar = useCallback(async () => {
    try {
      const [ev, disp] = await Promise.all([
        api(`/api/eventos/${id}`),
        api(`/api/ventas/eventos/${id}/disponibilidad`),
      ]);
      setEvento(ev);
      setZonas(unirZonas(ev, disp));
    } catch (e) {
      setError(mensajeDeError(e, { 404: "El evento no existe." }));
    }
  }, [id]);

  useEffect(() => {
    cargar();
  }, [cargar]);

  useEffect(() => {
    api("/api/eventos/tipos").then(setTipos).catch(() => setTipos([]));
  }, []);

  // Senal para «Para vos»: una vez por apertura, solo cliente y evento publicado.
  // No se espera la respuesta ni se muestran errores.
  const vistaAvisada = useRef(null);
  const esCliente = usuario?.rol === "cliente";
  useEffect(() => {
    if (!evento || evento.estado !== "publicado" || !esCliente || vistaAvisada.current === evento.id) return;
    vistaAvisada.current = evento.id;
    api("/api/descubrimiento/vistas", { method: "POST", body: { evento_id: evento.id } }).catch(() => {});
  }, [evento, esCliente]);

  function cambioSeleccion(fn) {
    clave.current = nuevaClave();
    setError("");
    fn();
  }

  function alternar(ticketId) {
    cambioSeleccion(() =>
      setAsientos((prev) => {
        const nueva = new Set(prev);
        if (nueva.has(ticketId)) nueva.delete(ticketId);
        else nueva.add(ticketId);
        return nueva;
      }),
    );
  }

  const generales = Object.entries(cantidades)
    .filter(([, c]) => c > 0)
    .map(([zonaId, cantidad]) => ({ zona_id: Number(zonaId), cantidad }));
  const total = asientos.size + generales.reduce((s, g) => s + g.cantidad, 0);

  async function reservar() {
    if (!usuario) {
      navigate("/login", { state: { volverA: `/eventos/${id}`, aviso: "Ingresá para reservar." } });
      return;
    }
    setEnviando(true);
    setError("");
    try {
      const reserva = await api("/api/ventas/reservas", {
        method: "POST",
        body: { evento_id: Number(id), asientos: [...asientos], generales },
        headers: { "Idempotency-Key": clave.current },
      });
      navigate(`/reservas/${reserva.id}`);
    } catch (e) {
      setError(mensajeDeError(e, { 403: "Solo los clientes pueden comprar entradas." }));
      if (e.status === 409) {
        // Otro comprador los tomó: se refresca la disponibilidad y se limpia la selección.
        clave.current = nuevaClave();
        setAsientos(new Set());
        setCantidades({});
        cargar();
      }
    } finally {
      setEnviando(false);
    }
  }

  if (!evento) return error ? <Mensaje>{error}</Mensaje> : <p className="tenue">Cargando evento…</p>;

  const aviso = AVISO_NO_A_LA_VENTA[evento.estado];
  const nombreTipo = tipos.find((t) => t.codigo === evento.tipo)?.nombre ?? evento.tipo;
  const fechaObj = new Date(evento.fecha);
  const fechaValida = !Number.isNaN(fechaObj.getTime());

  return (
    <section className="pila-l">
      <div className="cabecera-evento">
        <AficheEvento tipo={evento.tipo} etiqueta={nombreTipo} gris={Boolean(aviso)} />
        <div className="pila">
          <Link to="/" className="chico">
            ← Volver a la cartelera
          </Link>
          <h1>{evento.nombre}</h1>
          <div className="bloque-fecha">
            {fechaValida && (
              <div className="dia" aria-hidden="true">
                {String(fechaObj.getDate()).padStart(2, "0")}
                <small>{MESES[fechaObj.getMonth()]}</small>
              </div>
            )}
            <p>
              {formatearFecha(evento.fecha)} ·{" "}
              {[evento.recinto.nombre, evento.recinto.localidad, evento.recinto.provincia].filter(Boolean).join(", ")}
            </p>
          </div>
          <Clasificacion evento={evento} tipos={tipos} />
          {evento.descripcion && <p>{evento.descripcion}</p>}
        </div>
      </div>

      {aviso && <Mensaje tipo="info">{aviso}</Mensaje>}

      {!aviso && (
        <div className="pila">
          {zonas.map((z) => (
            <article key={z.id} className="panel tarjeta pila">
              <div className="entre">
                <h2>
                  {z.sector} · {z.nombre}
                </h2>
                <span className="chip neutro">{z.tipo === "numerada" ? "Numerada" : "General"}</span>
              </div>
              <p className="tenue dato chico">
                ${z.precio} por entrada · {z.disp.disponibles} disponibles
              </p>
              {z.tipo === "numerada" ? (
                <MapaDeAsientos zona={z} seleccion={asientos} alternar={alternar} />
              ) : (
                <label className="angosta" style={{ margin: 0 }}>
                  <span>Cantidad para {z.nombre}</span>
                  <input
                    type="number"
                    min="0"
                    max={z.disp.disponibles}
                    value={cantidades[z.id] ?? 0}
                    onChange={(e) => {
                      const valor = Math.max(0, Number(e.target.value) || 0);
                      cambioSeleccion(() => setCantidades((prev) => ({ ...prev, [z.id]: valor })));
                    }}
                  />
                </label>
              )}
            </article>
          ))}

          <Mensaje>{error}</Mensaje>
          <div className="acciones">
            <button type="button" className="btn prim" disabled={total === 0 || enviando} onClick={reservar}>
              Reservar{total > 0 ? ` (${total})` : ""}
            </button>
          </div>
        </div>
      )}

      {evento.estado === "publicado" && <Relacionados eventoId={evento.id} />}
    </section>
  );
}
