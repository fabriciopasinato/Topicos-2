import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import Campo from "../components/Campo.jsx";
import MarcoAcceso from "../components/MarcoAcceso.jsx";
import Mensaje from "../components/Mensaje.jsx";
import { useSesion } from "../auth/sesion.jsx";
import { erroresContrasenia } from "../datos.js";

export default function Restablecer() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const navigate = useNavigate();
  const { logout } = useSesion();
  const [contrasenia, setContrasenia] = useState("");
  const [repetida, setRepetida] = useState("");
  const [errorServidor, setErrorServidor] = useState("");
  const [vencido, setVencido] = useState(!token);
  const [error, setError] = useState("");

  const locales = erroresContrasenia(contrasenia, repetida);

  async function enviar(e) {
    e.preventDefault();
    if (Object.keys(locales).length) return;
    setError("");
    setErrorServidor("");
    try {
      await api("/api/auth/restablecer-contrasenia", { method: "POST", body: { token, contrasenia } });
      // El backend revocó todas las sesiones de la cuenta: la guardada ya no sirve.
      logout();
      navigate("/login", { state: { aviso: "Contraseña actualizada. Ya podés ingresar." } });
    } catch (err) {
      if (err.status === 400) setVencido(true);
      else if (err.errores?.contrasenia) setErrorServidor(err.errores.contrasenia);
      else setError(mensajeDeError(err));
    }
  }

  if (vencido) {
    return (
      <MarcoAcceso titulo="Link vencido." bajada="Pedí uno nuevo para seguir comprando en Tik-quet.">
        <h1>El link no es válido</h1>
        <p role="alert">El link venció o ya se usó. Pedí uno nuevo.</p>
        <Link to="/olvide" className="btn prim">
          Pedir otro link
        </Link>
      </MarcoAcceso>
    );
  }

  return (
    <MarcoAcceso titulo="Nueva contraseña." bajada="Elegí una frase larga y fácil de recordar.">
      <h1>Nueva contraseña</h1>
      <form onSubmit={enviar} noValidate>
        <Campo label="Contraseña nueva" nombre="contrasenia" type="password" value={contrasenia}
               onChange={(e) => setContrasenia(e.target.value)} error={locales.contrasenia || errorServidor} />
        <Campo label="Repetir contraseña" nombre="repetida" type="password" value={repetida}
               onChange={(e) => setRepetida(e.target.value)} error={locales.repetida} />
        <Mensaje>{error}</Mensaje>
        <button type="submit" className="btn prim ancho" disabled={!contrasenia || Object.keys(locales).length > 0}>
          Guardar contraseña
        </button>
      </form>
    </MarcoAcceso>
  );
}
