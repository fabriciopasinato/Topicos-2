import { useState } from "react";
import { Link } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import MarcoAcceso from "../components/MarcoAcceso.jsx";
import Mensaje from "../components/Mensaje.jsx";

export default function Olvide() {
  const [email, setEmail] = useState("");
  const [enviado, setEnviado] = useState(false);
  const [error, setError] = useState("");

  async function enviar(e) {
    e.preventDefault();
    setError("");
    try {
      await api("/api/auth/olvide-contrasenia", { method: "POST", body: { email } });
      setEnviado(true);
    } catch (err) {
      setError(mensajeDeError(err));
    }
  }

  if (enviado) {
    return (
      <MarcoAcceso titulo="Revisá tu email." bajada="El enlace para recuperar tu acceso vence en 30 minutos.">
        <h1>Revisá tu email</h1>
        {/* Mismo mensaje exista o no la cuenta: no revela que emails estan registrados. */}
        <p role="status">
          Si <strong>{email}</strong> está registrado, te enviamos un link para crear una contraseña nueva.
          Vence en 30 minutos.
        </p>
        <Link to="/login" className="btn sec">
          Volver a ingresar
        </Link>
      </MarcoAcceso>
    );
  }

  return (
    <MarcoAcceso titulo="Recuperá tu acceso." bajada="Te enviamos un enlace para crear una contraseña nueva.">
      <h1>Olvidé mi contraseña</h1>
      <form onSubmit={enviar}>
        <label>
          <span>Email</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <Mensaje>{error}</Mensaje>
        <button type="submit" className="btn prim ancho">
          Enviarme el link
        </button>
      </form>
    </MarcoAcceso>
  );
}
