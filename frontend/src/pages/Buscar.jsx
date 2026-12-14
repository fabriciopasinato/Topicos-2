import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import { MarcoEvento } from "../components/AficheEvento.jsx";
import Buscador from "../components/Buscador.jsx";
import EstadoVenta from "../components/EstadoVenta.jsx";
import Mensaje from "../components/Mensaje.jsx";
import { formatearFecha } from "./Cartelera.jsx";

const CUANDO = {
  hoy: "hoy",
  manana: "mañana",
  este_finde: "este finde",
  esta_semana: "esta semana",
  proximo_finde: "el próximo finde",
  este_mes: "este mes",
};

function textoCuando(i) {
  if (i.cuando === "fecha" && i.fecha) {
    return new Date(`${i.fecha}T12:00:00`).toLocaleDateString("es-AR", { day: "numeric", month: "long" });
  }
  return CUANDO[i.cuando] ?? "fechas elegidas";
}

/** Pastillas de la interpretacion: cada una sabe como quitarse de los filtros. */
function pastillas(i) {
  const lista = [];
  if (i.localidad) lista.push({ clave: "localidad", texto: i.localidad, sin: (f) => ({ ...f, localidad: null }) });
  if (i.cuando || i.desde) {
    lista.push({ clave: "cuando", texto: textoCuando(i), sin: (f) => ({ ...f, cuando: null, desde: null, hasta: null }) });
  }
  for (const g of i.generos) {
    lista.push({ clave: `g-${g.codigo}`, texto: g.nombre, sin: (f) => ({ ...f, generos: f.generos.filter((x) => x !== g.codigo) }) });
  }
  for (const t of i.tipos) {
    lista.push({ clave: `t-${t.codigo}`, texto: t.nombre, sin: (f) => ({ ...f, tipos: f.tipos.filter((x) => x !== t.codigo) }) });
  }
  return lista;
}

/** Filtros explicitos de la interpretacion vigente, para volver a buscar sin interpretar. */
function filtrosDe(i) {
  return {
    localidad: i.localidad,
    cuando: i.cuando,
    desde: i.desde,
    hasta: i.hasta,
    tipos: i.tipos.map((t) => t.codigo),
    generos: i.generos.map((g) => g.codigo),
  };
}

function urlExplicita(q, filtros) {
  const params = new URLSearchParams({ q, interpretar: "false" });
  for (const campo of ["localidad", "cuando", "desde", "hasta"]) {
    if (filtros[campo]) params.set(campo, filtros[campo]);
  }
  filtros.tipos.forEach((t) => params.append("tipos", t));
  filtros.generos.forEach((g) => params.append("generos", g));
  return `/buscar?${params}`;
}

export function TarjetaEvento({ evento }) {
  return (
    <li className="tarjeta tarjeta-evento">
      <MarcoEvento tipo={evento.tipo} etiqueta={evento.tipo_nombre} fecha={evento.fecha} />
      <div className="info">
        <h2>
          <Link to={`/eventos/${evento.evento_id}`}>{evento.nombre}</Link>
        </h2>
        <p className="dato chico">{formatearFecha(evento.fecha)}</p>
        <p className="lugar tenue">{[evento.recinto, evento.localidad].filter(Boolean).join(" · ")}</p>
        <p className="tenue chico">
          {[evento.tipo_nombre, evento.generos.map((g) => g.nombre).join(", ")].filter(Boolean).join(" · ")}
        </p>
        <div className="pie">
          <EstadoVenta estado={evento.estado_venta} />
        </div>
      </div>
    </li>
  );
}

export default function Buscar() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const q = params.get("q") ?? "";
  const [respuesta, setRespuesta] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!q.trim()) return;
    setRespuesta(null);
    setError("");
    api(`/api/descubrimiento/buscar?${params}`)
      .then(setRespuesta)
      .catch((e) =>
        setError(mensajeDeError(e, { 422: "Escribí qué buscás (hasta 300 caracteres).", 502: "La búsqueda no está disponible en este momento.", 503: "La búsqueda no está disponible en este momento." })),
      );
  }, [params, q]);

  const quitar = (pastilla) => navigate(urlExplicita(q, pastilla.sin(filtrosDe(respuesta.interpretacion))));

  return (
    <section className="pila-l">
      <div className="pila">
        <h1>Buscar</h1>
        <Buscador key={q} inicial={q} />
      </div>
      <Mensaje>{error}</Mensaje>
      {q.trim() && !respuesta && !error && <p className="tenue">Buscando…</p>}
      {respuesta && (
        <>
          {pastillas(respuesta.interpretacion).length > 0 && (
            <ul className="pastillas" aria-label="Filtros de la búsqueda">
              {pastillas(respuesta.interpretacion).map((p) => (
                <li key={p.clave} className="pastilla">
                  <span>{p.texto}</span>
                  <button type="button" className="quitar" aria-label={`Quitar ${p.texto}`} onClick={() => quitar(p)}>
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}
          {respuesta.resultados.length === 0 ? (
            <div className="vacio">
              <p>No encontramos eventos para esta búsqueda. Probá quitando algún filtro.</p>
            </div>
          ) : (
            <ul className="grilla-eventos">
              {respuesta.resultados.map((e) => (
                <TarjetaEvento key={e.evento_id} evento={e} />
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
