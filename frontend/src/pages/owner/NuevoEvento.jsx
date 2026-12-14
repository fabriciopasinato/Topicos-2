import { Link, useNavigate } from "react-router-dom";
import FormularioEvento from "./FormularioEvento.jsx";

export default function NuevoEvento() {
  const navigate = useNavigate();
  return (
    <section className="media pila-l">
      <div className="pila">
        <Link to="/owner" className="chico">
          ← Mis eventos
        </Link>
        <h1>Nuevo evento</h1>
      </div>
      <div className="panel tarjeta">
        <FormularioEvento alGuardar={(evento) => navigate(`/owner/eventos/${evento.id}`)} />
      </div>
    </section>
  );
}
