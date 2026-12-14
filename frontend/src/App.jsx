import { useEffect, useState } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { configurarAlFallarAuth } from "./api/client.js";
import { AVISO_SESION_CERRADA, SesionProvider, useSesion } from "./auth/sesion.jsx";
import AdminEventOwners from "./pages/admin/AdminEventOwners.jsx";
import AdminUsuario from "./pages/admin/AdminUsuario.jsx";
import AdminUsuarios from "./pages/admin/AdminUsuarios.jsx";
import CambiarContrasenia from "./pages/CambiarContrasenia.jsx";
import Cartelera from "./pages/Cartelera.jsx";
import Compras from "./pages/Compras.jsx";
import AdminDevoluciones from "./pages/AdminDevoluciones.jsx";
import Buscar from "./pages/Buscar.jsx";
import Evento from "./pages/Evento.jsx";
import Login from "./pages/Login.jsx";
import Olvide from "./pages/Olvide.jsx";
import Perfil from "./pages/Perfil.jsx";
import GestionEvento from "./pages/owner/GestionEvento.jsx";
import MisEventos from "./pages/owner/MisEventos.jsx";
import NuevoEvento from "./pages/owner/NuevoEvento.jsx";
import Registro from "./pages/Registro.jsx";
import Reserva from "./pages/Reserva.jsx";
import Restablecer from "./pages/Restablecer.jsx";
import Verificar from "./pages/Verificar.jsx";

function AlLogin() {
  const { avisoCierre } = useSesion();
  return <Navigate to="/login" replace state={avisoCierre ? { aviso: avisoCierre } : undefined} />;
}

export const ROLES_GESTORES = ["event_owner", "administrador"];

const INICIAL_ROL = { administrador: "A", event_owner: "E", cliente: "C" };

function useEsCelular() {
  const [celular, setCelular] = useState(() =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(max-width: 720px)").matches
      : false,
  );
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return undefined;
    const mql = window.matchMedia("(max-width: 720px)");
    setCelular(mql.matches);
    const alCambiar = (e) => setCelular(e.matches);
    mql.addEventListener("change", alCambiar);
    return () => mql.removeEventListener("change", alCambiar);
  }, []);
  return celular;
}

function SoloConSesion({ children }) {
  const { usuario } = useSesion();
  return usuario ? children : <AlLogin />;
}

/** Solo para los roles indicados; el resto vuelve a la portada. */
function SoloRol({ roles, children }) {
  const { usuario } = useSesion();
  if (!usuario) return <AlLogin />;
  return roles.includes(usuario.rol) ? children : <Navigate to="/" replace />;
}

function claseLink(pathname, destino, exacto = false) {
  const activo = exacto ? pathname === destino : pathname === destino || pathname.startsWith(`${destino}/`);
  return activo ? "actual" : undefined;
}

function EnlacesRol({ usuario, pathname }) {
  return (
    <>
      <Link to="/" className={claseLink(pathname, "/", true)}>
        Cartelera
      </Link>
      <Link to="/buscar" className={claseLink(pathname, "/buscar")}>
        Buscar
      </Link>
      {usuario && (
        <>
          {usuario.rol === "administrador" && (
            <Link to="/admin/usuarios" className={claseLink(pathname, "/admin/usuarios")}>
              Administración
            </Link>
          )}
          {ROLES_GESTORES.includes(usuario.rol) && (
            <Link to="/owner" className={claseLink(pathname, "/owner")}>
              Mis eventos
            </Link>
          )}
          {usuario.rol === "administrador" && (
            <Link to="/admin/devoluciones" className={claseLink(pathname, "/admin/devoluciones")}>
              Devoluciones
            </Link>
          )}
          <Link to="/compras" className={claseLink(pathname, "/compras")}>
            Mis compras
          </Link>
          <Link to="/perfil" className={claseLink(pathname, "/perfil")}>
            Mi perfil
          </Link>
        </>
      )}
    </>
  );
}

function Encabezado({ esCelular }) {
  const { usuario, logout } = useSesion();
  const { pathname } = useLocation();
  return (
    <header className="app-barra encabezado">
      <div className="contenedor barra-interna">
        <Link to="/" className="marca">
          <img className="logo" src="/marca/logo/tikquet-logo-horizontal.svg" alt="Tik-quet" />
        </Link>
        {!esCelular && (
          <nav aria-label="Navegación principal">
            <EnlacesRol usuario={usuario} pathname={pathname} />
          </nav>
        )}
        <div className="usuario">
          {usuario ? (
            <>
              <span className="avatar" aria-hidden="true">
                {INICIAL_ROL[usuario.rol] ?? "U"}
              </span>
              <button type="button" className="enlace" onClick={logout}>
                Salir
              </button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn sec chico">
                Ingresar
              </Link>
              {!esCelular && (
                <Link to="/registro" className="btn prim chico">
                  Registrarme
                </Link>
              )}
            </>
          )}
        </div>
      </div>
    </header>
  );
}

function BarraMovil() {
  const { usuario } = useSesion();
  const { pathname } = useLocation();
  return (
    <nav className="app-tabbar" aria-label="Navegación principal">
      <Link to="/" className={claseLink(pathname, "/", true)}>
        Cartelera
      </Link>
      <Link to="/buscar" className={claseLink(pathname, "/buscar")}>
        Buscar
      </Link>
      {usuario ? (
        <>
          {usuario.rol === "administrador" ? (
            <Link to="/admin/devoluciones" className={claseLink(pathname, "/admin/devoluciones")}>
              Devoluciones
            </Link>
          ) : ROLES_GESTORES.includes(usuario.rol) ? (
            <Link to="/owner" className={claseLink(pathname, "/owner")}>
              Mis eventos
            </Link>
          ) : (
            <Link to="/compras" className={claseLink(pathname, "/compras")}>
              Mis compras
            </Link>
          )}
          <Link to="/perfil" className={claseLink(pathname, "/perfil")}>
            Mi perfil
          </Link>
        </>
      ) : (
        <Link to="/login" className={claseLink(pathname, "/login")}>
          Ingresar
        </Link>
      )}
    </nav>
  );
}

function Rutas() {
  const navigate = useNavigate();
  const esCelular = useEsCelular();

  useEffect(() => {
    configurarAlFallarAuth(() =>
      navigate("/login", { state: { aviso: AVISO_SESION_CERRADA } }),
    );
  }, [navigate]);

  const admin = (pagina) => <SoloRol roles={["administrador"]}>{pagina}</SoloRol>;

  return (
    <>
      <Encabezado esCelular={esCelular} />
      <main className="contenedor pagina">
        <Routes>
          <Route path="/" element={<Cartelera />} />
          <Route path="/buscar" element={<Buscar />} />
          <Route path="/login" element={<Login />} />
          <Route path="/registro" element={<Registro />} />
          <Route path="/verificar" element={<Verificar />} />
          <Route path="/olvide" element={<Olvide />} />
          <Route path="/restablecer" element={<Restablecer />} />
          <Route path="/eventos/:id" element={<Evento />} />
          <Route path="/reservas/:id" element={<SoloConSesion><Reserva /></SoloConSesion>} />
          <Route path="/compras" element={<SoloConSesion><Compras /></SoloConSesion>} />
          <Route path="/perfil" element={<SoloConSesion><Perfil /></SoloConSesion>} />
          <Route path="/perfil/contrasenia" element={<SoloConSesion><CambiarContrasenia /></SoloConSesion>} />
          <Route path="/admin/usuarios" element={admin(<AdminUsuarios />)} />
          <Route path="/admin/usuarios/:id" element={admin(<AdminUsuario />)} />
          <Route path="/admin/event-owners" element={admin(<AdminEventOwners />)} />
          <Route path="/owner" element={<SoloRol roles={ROLES_GESTORES}><MisEventos /></SoloRol>} />
          <Route path="/owner/eventos/nuevo" element={<SoloRol roles={ROLES_GESTORES}><NuevoEvento /></SoloRol>} />
          <Route path="/owner/eventos/:id" element={<SoloRol roles={ROLES_GESTORES}><GestionEvento /></SoloRol>} />
          <Route path="/admin/devoluciones" element={<SoloRol roles={["administrador"]}><AdminDevoluciones /></SoloRol>} />
          <Route path="*" element={<p>Página no encontrada.</p>} />
        </Routes>
      </main>
      {esCelular && <BarraMovil />}
    </>
  );
}

/** App con un router configurable (los tests usan MemoryRouter). */
export function AppConRouter({ Router = BrowserRouter, routerProps = {} }) {
  return (
    <SesionProvider>
      <Router {...routerProps}>
        <Rutas />
      </Router>
    </SesionProvider>
  );
}

export default function App() {
  return <AppConRouter />;
}
