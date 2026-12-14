/** Marco dividido de acceso: panel de marca en Tinta Noche a la izquierda y formulario a la derecha. */
export default function MarcoAcceso({
  titulo = "Tu entrada, en un tik.",
  bajada = "Recitales, teatro, deporte, festivales y conferencias.",
  ancho = false,
  children,
}) {
  return (
    <section className={`acceso${ancho ? " ancho" : ""}`}>
      <div className="acceso-marca" aria-hidden="true">
        <img src="/marca/logo/tikquet-isotipo.svg" alt="" />
        <p className="display">{titulo}</p>
        <p>{bajada}</p>
      </div>
      <div className="acceso-form pila">{children}</div>
    </section>
  );
}
