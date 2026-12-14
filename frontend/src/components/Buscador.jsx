import { useState } from "react";
import { useNavigate } from "react-router-dom";

export const MAX_BUSQUEDA = 300;

/** Caja de busqueda en lenguaje natural: lleva a /buscar?q=... */
export default function Buscador({ inicial = "" }) {
  const navigate = useNavigate();
  const [q, setQ] = useState(inicial);

  function buscar(e) {
    e.preventDefault();
    const texto = q.trim();
    if (texto) navigate(`/buscar?${new URLSearchParams({ q: texto })}`);
  }

  return (
    <form className="buscador" role="search" onSubmit={buscar}>
      <input
        type="search"
        aria-label="Buscar eventos"
        placeholder="Por ejemplo: cumbia hoy en La Plata"
        maxLength={MAX_BUSQUEDA}
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <button type="submit" className="btn prim" disabled={!q.trim()}>
        Buscar
      </button>
    </form>
  );
}
