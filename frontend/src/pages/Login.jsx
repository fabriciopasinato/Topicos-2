import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, mensajeDeError } from "../api/client.js";
import MarcoAcceso from "../components/MarcoAcceso.jsx";
import Mensaje from "../components/Mensaje.jsx";
import { useSesion } from "../auth/sesion.jsx";

export default function Login() {
  const { login } = useSesion();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [codigo, setCodigo] = useState(null);
  const [info, setInfo] = useState("");
  const [enviando, setEnviando] = useState(false);

  async function enviar(e) {
    e.preventDefault();
    setError("");
    setInfo("");
    setCodigo(null);
    setEnviando(true);
    try {
      await login(email, password);
      navigate(location.state?.volverA || "/", { replace: true });
    } catch (err) {
      setCodigo(err.codigo ?? null);
      setError(mensajeDeError(err, { 401: "Email o contraseña incorrectos." }));
    } finally {
      setEnviando(false);
    }
  }

  async function reenviar() {
    try {
      await api("/api/auth/reenviar-verificacion", { method: "POST", body: { email } });
      setError("");
      setInfo("Te enviamos un nuevo email de verificación.");
    } catch (err) {
      setError(mensajeDeError(err));
    }
  }

  return (
    <MarcoAcceso bajada="Tu entrada, en un tik. Tus compras y tus eventos te esperan.">
      <h1>Ingresar</h1>
      <Mensaje tipo="info">{location.state?.aviso}</Mensaje>
      <form onSubmit={enviar}>
        <label>
          <span>Email</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label>
          <span>Contraseña</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <Mensaje>{error}</Mensaje>
        <Mensaje tipo="info">{info}</Mensaje>
        {codigo === "email_no_verificado" && (
          <button type="button" className="secundario ancho" onClick={reenviar}>
            Reenviar email de verificación
          </button>
        )}
        <button type="submit" className="btn prim ancho" disabled={enviando}>
          Ingresar
        </button>
      </form>
      <p className="chico">
        <Link to="/olvide">Olvidé mi contraseña</Link>
      </p>
      <hr className="separador" />
      <p className="chico secundario">
        ¿No tenés cuenta? <Link to="/registro">Registrate</Link>
      </p>
    </MarcoAcceso>
  );
}
