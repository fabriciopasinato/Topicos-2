import { useCallback, useEffect, useRef, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { api } from "../api/client.js";

const REINTENTO_MISMA_VENTANA_MS = 2000;
const REINTENTO_TRAS_ERROR_MS = 2000;
const REINTENTO_MAXIMO_MS = 30000;

function formatearCuenta(segundos) {
  const s = Math.max(0, segundos ?? 0);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function textoDeCuenta(segundos) {
  return segundos > 0 ? `Cambia en ${formatearCuenta(segundos)}` : "Actualizando…";
}

/**
 * Codigos de acceso de las entradas vigentes del cliente. Pide una vez por
 * ventana para todas las entradas y programa la siguiente consulta con los
 * segundos que informa ventas, sin depender del reloj del dispositivo.
 * Si una consulta falla conserva los ultimos codigos y reintenta sola, cada
 * vez mas espaciado, y enseguida al volver la conexion o la pestaña.
 */
export function useCodigosDeAcceso(activo) {
  const [codigos, setCodigos] = useState({});
  const [segundos, setSegundos] = useState(null);
  const [error, setError] = useState(false);
  const temporizador = useRef(null);
  const ultimoVence = useRef(null);
  const fallos = useRef(0);
  const montado = useRef(true);

  const pedir = useCallback(async () => {
    clearTimeout(temporizador.current);
    try {
      const r = await api("/api/ventas/compras/qr");
      if (!montado.current) return;
      const mismaVentana = r.vence_at === ultimoVence.current;
      ultimoVence.current = r.vence_at;
      setCodigos(Object.fromEntries(r.codigos.map((c) => [c.orden_item_id, c.contenido])));
      setSegundos(r.segundos_restantes);
      setError(false);
      fallos.current = 0;
      const espera = mismaVentana ? REINTENTO_MISMA_VENTANA_MS : (r.segundos_restantes + 1) * 1000;
      temporizador.current = setTimeout(pedir, espera);
    } catch {
      if (!montado.current) return;
      setError(true);
      fallos.current += 1;
      const espera = Math.min(REINTENTO_TRAS_ERROR_MS * 2 ** (fallos.current - 1), REINTENTO_MAXIMO_MS);
      temporizador.current = setTimeout(pedir, espera);
    }
  }, []);

  useEffect(() => {
    montado.current = true;
    return () => {
      montado.current = false;
      clearTimeout(temporizador.current);
    };
  }, []);

  useEffect(() => {
    if (!activo) return undefined;
    pedir();
    const alVolver = () => {
      if (document.visibilityState === "visible") pedir();
    };
    window.addEventListener("online", pedir);
    document.addEventListener("visibilitychange", alVolver);
    return () => {
      window.removeEventListener("online", pedir);
      document.removeEventListener("visibilitychange", alVolver);
    };
  }, [activo, pedir]);

  const contando = segundos !== null;
  useEffect(() => {
    if (!contando) return undefined;
    const intervalo = setInterval(() => setSegundos((s) => (s > 0 ? s - 1 : 0)), 1000);
    return () => clearInterval(intervalo);
  }, [contando]);

  return { codigos, segundos, error, reintentar: pedir };
}

export function QrCodigo({ contenido, titulo, tamanio }) {
  return (
    <span className="qr" data-contenido={contenido}>
      <QRCodeSVG value={contenido} size={tamanio} title={titulo} marginSize={2} bgColor="#FFFFFF" fgColor="#1A1423" />
    </span>
  );
}

/** QR en grande para escanear en el acceso. Lee el codigo del mismo estado que el talon. */
export function QrAmpliado({ entrada, contenido, segundos, alCerrar }) {
  const dialogo = useRef(null);
  const cerrar = useRef(null);

  useEffect(() => {
    const d = dialogo.current;
    d.showModal();
    cerrar.current.focus();
    return () => {
      if (d.open) d.close();
    };
  }, []);

  return (
    <dialog
      ref={dialogo}
      className="qr-ampliado"
      aria-labelledby="qr-ampliado-titulo"
      onClose={alCerrar}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          dialogo.current.close();
        }
      }}
    >
      <div className="pila centro">
        <h2 id="qr-ampliado-titulo">{entrada.nombre}</h2>
        <p className="dato">{entrada.acceso}</p>
        {contenido ? (
          <QrCodigo contenido={contenido} titulo={`QR ampliado de la entrada ${entrada.acceso} de ${entrada.nombre}`} tamanio={280} />
        ) : (
          <p className="tenue">El QR de esta entrada ya no está disponible.</p>
        )}
        <p className="chico tenue dato">{textoDeCuenta(segundos)}</p>
        <button type="button" className="btn prim" ref={cerrar} onClick={() => dialogo.current.close()}>
          Cerrar
        </button>
      </div>
    </dialog>
  );
}
