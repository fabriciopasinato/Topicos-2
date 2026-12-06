import { useEffect, useRef, useState } from "react";
import { api, mensajeDeError } from "../../api/client.js";
import Mensaje from "../../components/Mensaje.jsx";
import { PROVINCIAS } from "../../datos.js";
import { aIso, mensaje, puede } from "./comun.js";

export const MAX_GENEROS = 5;

function separar(texto) {
  return texto.split(",").map((s) => s.trim()).filter(Boolean);
}

function NuevoRecinto({ alCrear }) {
  const [abierto, setAbierto] = useState(false);
  const [nombre, setNombre] = useState("");
  const [direccion, setDireccion] = useState("");
  const [localidad, setLocalidad] = useState("");
  const [provincia, setProvincia] = useState("");
  const [error, setError] = useState("");

  async function crear() {
    try {
      alCrear(await api("/api/eventos/recintos", { method: "POST", body: { nombre, direccion, localidad, provincia } }));
      setAbierto(false);
      setNombre("");
      setDireccion("");
      setLocalidad("");
      setProvincia("");
    } catch (e) {
      setError(mensaje(e, "Revisá el nombre del recinto."));
    }
  }

  if (!abierto) {
    return (
      <div>
        <button type="button" className="enlace" onClick={() => setAbierto(true)}>
          Agregar un recinto
        </button>
      </div>
    );
  }
  return (
    <div className="alta-recinto">
      <div className="grilla-campos">
        <label>
          <span>Nombre del recinto</span>
          <input value={nombre} onChange={(e) => setNombre(e.target.value)} />
        </label>
        <label>
          <span>Dirección</span>
          <input value={direccion} onChange={(e) => setDireccion(e.target.value)} />
        </label>
        <label>
          <span>Localidad</span>
          <input value={localidad} onChange={(e) => setLocalidad(e.target.value)} />
        </label>
        <label>
          <span>Provincia</span>
          <select value={provincia} onChange={(e) => setProvincia(e.target.value)}>
            <option value="">Elegí una provincia</option>
            {PROVINCIAS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Mensaje>{error}</Mensaje>
      <div className="acciones">
        <button type="button" className="secundario chico" disabled={!nombre.trim() || !localidad.trim() || !provincia} onClick={crear}>
          Guardar recinto
        </button>
      </div>
    </div>
  );
}

/** Generos que admite la categoria elegida (hasta MAX_GENEROS). Al cambiar la
 *  categoria, el formulario quita los que dejan de corresponder y avisa. */
function SelectorGeneros({ tipo, disponibles, elegidos, alternar }) {
  if (!tipo) return <p className="tenue chico">Elegí una categoría para ver sus géneros.</p>;
  const lleno = elegidos.length >= MAX_GENEROS;
  return (
    <fieldset className="pila">
      <legend>Géneros (hasta {MAX_GENEROS})</legend>
      {disponibles.length === 0 && <p className="tenue chico">Esta categoría no tiene géneros.</p>}
      <div className="opciones">
        {disponibles.map((g) => {
          const elegido = elegidos.includes(g.codigo);
          return (
            <label key={g.codigo} className="opcion">
              <input
                type="checkbox"
                checked={elegido}
                disabled={!elegido && lleno}
                onChange={() => alternar(g.codigo)}
              />
              <span>{g.nombre}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

/** Alta (sin `evento`) o edición de un evento. La fecha solo se elige en el alta. */
export default function FormularioEvento({ evento, alGuardar }) {
  const edicion = Boolean(evento);
  const [tipos, setTipos] = useState([]);
  const [recintos, setRecintos] = useState([]);
  const [datos, setDatos] = useState({
    nombre: evento?.nombre ?? "",
    fecha: "",
    recinto_id: evento?.recinto.id ?? "",
    tipo: evento?.tipo ?? "",
    generos: (evento?.generos ?? []).map((g) => g.codigo),
    organizador: evento?.organizador?.nombre ?? "",
    participantes: (evento?.participantes ?? []).map((p) => p.nombre).join(", "),
    descripcion: evento?.descripcion ?? "",
  });
  const [generos, setGeneros] = useState([]);
  // Nombres de los generos ya vistos y los elegidos vigentes, para el aviso al cambiar de categoria.
  const nombres = useRef(new Map((evento?.generos ?? []).map((g) => [g.codigo, g.nombre])));
  const elegidos = useRef(datos.generos);
  elegidos.current = datos.generos;
  const [avisoGeneros, setAvisoGeneros] = useState("");
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [enviando, setEnviando] = useState(false);
  const recintoEditable = !edicion || puede(evento, "cambiar_recinto");

  useEffect(() => {
    Promise.all([api("/api/eventos/tipos"), api("/api/eventos/recintos")])
      .then(([t, r]) => {
        setTipos(t);
        setRecintos(r);
      })
      .catch((e) => setError(mensajeDeError(e)));
  }, []);

  // Generos de la categoria elegida. Los elegidos que esa categoria no admite se quitan.
  useEffect(() => {
    if (!datos.tipo) {
      setGeneros([]);
      return;
    }
    let vigente = true;
    api(`/api/eventos/generos?tipo=${encodeURIComponent(datos.tipo)}`)
      .then((lista) => {
        if (!vigente) return;
        setGeneros(lista);
        lista.forEach((g) => nombres.current.set(g.codigo, g.nombre));
        const admitidos = new Set(lista.map((g) => g.codigo));
        const quitados = elegidos.current.filter((g) => !admitidos.has(g));
        if (quitados.length === 0) return;
        const texto = quitados.map((g) => nombres.current.get(g) ?? g).join(", ");
        setAvisoGeneros(
          quitados.length === 1
            ? `Se quitó el género ${texto}: no corresponde a la categoría elegida.`
            : `Se quitaron los géneros ${texto}: no corresponden a la categoría elegida.`,
        );
        setDatos((d) => ({ ...d, generos: d.generos.filter((g) => admitidos.has(g)) }));
      })
      .catch(() => vigente && setGeneros([]));
    return () => {
      vigente = false;
    };
  }, [datos.tipo]);

  const cambiar = (campo) => (e) => setDatos((d) => ({ ...d, [campo]: e.target.value }));
  const cambiarTipo = (e) => {
    setAvisoGeneros("");
    setDatos((d) => ({ ...d, tipo: e.target.value }));
  };
  const alternarGenero = (codigo) =>
    setDatos((d) => ({
      ...d,
      generos: d.generos.includes(codigo) ? d.generos.filter((g) => g !== codigo) : [...d.generos, codigo],
    }));

  async function guardar(e) {
    e.preventDefault();
    setEnviando(true);
    setError("");
    setAviso("");
    const cuerpo = {
      nombre: datos.nombre,
      tipo: datos.tipo,
      generos: datos.generos,
      organizador: datos.organizador,
      participantes: separar(datos.participantes),
      descripcion: datos.descripcion,
    };
    if (recintoEditable) cuerpo.recinto_id = Number(datos.recinto_id);
    try {
      const guardado = edicion
        ? await api(`/api/eventos/${evento.id}`, { method: "PATCH", body: cuerpo })
        : await api("/api/eventos", { method: "POST", body: { ...cuerpo, fecha: aIso(datos.fecha) } });
      if (edicion) setAviso("Cambios guardados.");
      alGuardar(guardado);
    } catch (err) {
      setError(mensaje(err, "Revisá los datos del evento."));
    } finally {
      setEnviando(false);
    }
  }

  const completo =
    datos.nombre.trim() && datos.tipo && datos.organizador.trim() && datos.recinto_id && (edicion || datos.fecha);

  return (
    <form onSubmit={guardar}>
      <label>
        <span>Nombre</span>
        <input value={datos.nombre} onChange={cambiar("nombre")} />
      </label>
      <div className={!edicion ? "campos-2" : undefined}>
        {!edicion && (
          <label>
            <span>Fecha y hora de inicio</span>
            <input type="datetime-local" value={datos.fecha} onChange={cambiar("fecha")} />
          </label>
        )}
        <label>
          <span>Categoría</span>
          <select value={datos.tipo} onChange={cambiarTipo}>
            <option value="">Elegí una categoría</option>
            {tipos.map((t) => (
              <option key={t.codigo} value={t.codigo}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
      </div>
      <SelectorGeneros tipo={datos.tipo} disponibles={generos} elegidos={datos.generos} alternar={alternarGenero} />
      <Mensaje tipo="info">{avisoGeneros}</Mensaje>
      <label>
        <span>Recinto</span>
        <select value={datos.recinto_id} onChange={cambiar("recinto_id")} disabled={!recintoEditable}>
          <option value="">Elegí un recinto</option>
          {recintos.map((r) => (
            <option key={r.id} value={r.id}>
              {r.localidad ? `${r.nombre} (${r.localidad})` : r.nombre}
            </option>
          ))}
        </select>
      </label>
      {recintoEditable && (
        <NuevoRecinto
          alCrear={(r) => {
            setRecintos((rs) => [...rs, r]);
            setDatos((d) => ({ ...d, recinto_id: r.id }));
          }}
        />
      )}
      <label>
        <span>Organizador</span>
        <input value={datos.organizador} onChange={cambiar("organizador")} />
      </label>
      <label>
        <span>Participantes (separados por coma)</span>
        <input value={datos.participantes} onChange={cambiar("participantes")} />
      </label>
      <label>
        <span>Descripción</span>
        <textarea value={datos.descripcion} onChange={cambiar("descripcion")} />
      </label>
      <Mensaje>{error}</Mensaje>
      <Mensaje tipo="info">{aviso}</Mensaje>
      <div>
        <button type="submit" className="btn prim" disabled={!completo || enviando}>
          {edicion ? "Guardar cambios" : "Crear evento"}
        </button>
      </div>
    </form>
  );
}
