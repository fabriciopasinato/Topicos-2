import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { API, server } from "../test/server.js";
import { iniciarSesion, renderEn } from "../test/utilidades.jsx";

// Sin detalle de eventos ni codigos salvo que el test los registre.
beforeEach(() => {
  server.use(
    http.get(`${API}/api/eventos/:id`, () => HttpResponse.json({ detail: "no encontrado" }, { status: 404 })),
    http.get(`${API}/api/ventas/compras/qr`, () =>
      HttpResponse.json({ ventana_segundos: 300, vence_at: "2026-12-20T21:05:00Z", segundos_restantes: 240, codigos: [] }),
    ),
  );
});

function ticket(orden_item_id, extra = {}) {
  return {
    orden_item_id, ticket_id: orden_item_id + 100, evento_id: 1, zona_id: 10, tipo_zona: "numerada",
    fila: "A", numero: orden_item_id, precio: 1500, evento_fecha_inicio: "2026-12-20T21:00:00Z",
    evento_cancelado: false, evento_estado: "activo", devolucion: null, ...extra,
  };
}

function orden(id, tickets) {
  return { id, reserva_id: id + 50, total: 1500 * tickets.length, created_at: "2026-11-07T20:00:00Z", tickets };
}

function detalleEvento(id, nombre, extra = {}) {
  return {
    id, nombre, fecha: "2026-12-20T21:00:00Z", estado: "publicado", owner_id: 10, tipo: "recital",
    organizador: null, participantes: [], generos: [], descripcion: "", operaciones_pendientes: [],
    recinto: { id: 5, nombre: "Teatro Coliseo", direccion: "Calle 7", localidad: "La Plata", provincia: "Buenos Aires" },
    sectores: [
      {
        id: 1, nombre: "Platea",
        zonas: [
          { id: 10, nombre: "Platea baja", tipo: "numerada", capacidad: 3, precio: 1500, asientos: [] },
          { id: 20, nombre: "Pullman", tipo: "general", capacidad: 10, precio: 800, asientos: [] },
        ],
      },
    ],
    ...extra,
  };
}

/** Registra compras y detalles de eventos; devuelve cuantas veces se pidio cada evento. */
function simular(ordenes, eventos = {}) {
  const pedidos = {};
  server.use(
    http.get(`${API}/api/ventas/compras`, () => HttpResponse.json(ordenes)),
    http.get(`${API}/api/eventos/:id`, ({ params }) => {
      pedidos[params.id] = (pedidos[params.id] ?? 0) + 1;
      const evento = eventos[params.id];
      if (evento === undefined) return HttpResponse.json({ detail: "no encontrado" }, { status: 404 });
      if (evento === "error") return HttpResponse.json({ detail: "falla" }, { status: 503 });
      return HttpResponse.json(evento);
    }),
  );
  return pedidos;
}

function entradas() {
  return screen.getAllByTestId("entrada");
}

describe("datos del evento en cada entrada", () => {
  test("muestra el evento, el recinto con su localidad, el sector y la zona", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])], { 1: detalleEvento(1, "Noche de Jazz") });
    renderEn("/compras");

    expect(await screen.findByText("Noche de Jazz")).toBeInTheDocument();
    const entrada = entradas()[0];
    expect(within(entrada).getByText("Teatro Coliseo · La Plata")).toBeInTheDocument();
    expect(within(entrada).getByText("Platea · Platea baja")).toBeInTheDocument();
    expect(within(entrada).getByText("Asiento A-1 · $1500")).toBeInTheDocument();
  });

  test("pide el detalle una sola vez por evento", async () => {
    iniciarSesion();
    const pedidos = simular(
      [orden(9, [ticket(1), ticket(2)]), orden(10, [ticket(3), ticket(4, { zona_id: 20, fila: null, numero: null })])],
      { 1: detalleEvento(1, "Noche de Jazz") },
    );
    renderEn("/compras");

    expect(await screen.findAllByText("Noche de Jazz")).toHaveLength(4);
    expect(screen.getByText("Platea · Pullman")).toBeInTheDocument();
    expect(pedidos).toEqual({ 1: 1 });
  });

  test("si un evento no responde muestra «Evento #id» y el resto completo", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1), ticket(2, { evento_id: 2 })])], { 1: detalleEvento(1, "Noche de Jazz"), 2: "error" });
    renderEn("/compras");

    expect(await screen.findByText("Noche de Jazz")).toBeInTheDocument();
    const caida = entradas()[1];
    expect(await within(caida).findByText("Evento #2")).toBeInTheDocument();
    expect(within(caida).getByText("Asiento A-2 · $1500")).toBeInTheDocument();
    expect(within(caida).queryByText(/Teatro Coliseo/)).not.toBeInTheDocument();
  });

  test("recinto sin localidad", async () => {
    iniciarSesion();
    const evento = detalleEvento(1, "Noche de Jazz");
    evento.recinto = { id: 5, nombre: "Teatro Coliseo", direccion: "" };
    simular([orden(9, [ticket(1)])], { 1: evento });
    renderEn("/compras");

    expect(await screen.findByText("Teatro Coliseo")).toBeInTheDocument();
  });

  test("evento cancelado con su nombre, anulado y sin insignia de estado", async () => {
    iniciarSesion();
    simular(
      [orden(9, [ticket(1, { evento_cancelado: true, evento_estado: "cancelado" })])],
      { 1: detalleEvento(1, "Noche de Jazz", { estado: "cancelado" }) },
    );
    renderEn("/compras");

    const nombre = await screen.findByText("Noche de Jazz");
    const entrada = entradas()[0];
    expect(entrada).toContainElement(nombre);
    expect(within(entrada).queryByText(/Evento cancelado/)).not.toBeInTheDocument();
    expect(entrada.querySelector(".entrada")).toHaveClass("anulada");
    expect(qrDe(entrada)).toBeNull();
  });

  test("evento ya iniciado sin insignia de estado y con su QR", async () => {
    iniciarSesion();
    simular(
      [orden(9, [ticket(1, { evento_estado: "finalizado", evento_fecha_inicio: "2026-12-20T19:00:00Z" })])],
      { 1: detalleEvento(1, "Noche de Jazz") },
    );
    simularQr(() => HttpResponse.json(respuestaQr({ 1: "TQ1.1.7.CCCC" })));
    renderEn("/compras");

    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.7.CCCC"));
    const entrada = entradas()[0];
    expect(within(entrada).queryByText(/Evento finalizado/)).not.toBeInTheDocument();
    expect(entrada.querySelector(".entrada")).not.toHaveClass("anulada");
  });
});

function respuestaQr(contenidos, segundos = 240, venceAt = "2026-12-20T21:05:00Z") {
  return {
    ventana_segundos: 300, vence_at: venceAt, segundos_restantes: segundos,
    codigos: Object.entries(contenidos).map(([id, contenido]) => ({ orden_item_id: Number(id), contenido })),
  };
}

/** Registra la consulta de codigos; `responder(n)` arma la respuesta de la llamada n (desde 1). */
function simularQr(responder) {
  const llamadas = { n: 0 };
  server.use(
    http.get(`${API}/api/ventas/compras/qr`, () => {
      llamadas.n += 1;
      return responder(llamadas.n);
    }),
  );
  return llamadas;
}

const qrDe = (entrada) => entrada.querySelector("[data-contenido]");

describe("QR rotativo en el talón", () => {
  test("la entrada vigente muestra su QR con la cuenta regresiva y la no vigente no", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1), ticket(2, { devolucion: { id: 5, estado: "aprobada" } })])], { 1: detalleEvento(1, "Noche de Jazz") });
    simularQr(() => HttpResponse.json(respuestaQr({ 1: "TQ1.1.7.AAAA" })));
    renderEn("/compras");

    expect(await screen.findByTitle("QR de la entrada Asiento A-1 de Noche de Jazz")).toBeInTheDocument();
    const [vigente, devuelta] = entradas();
    expect(qrDe(vigente)).toHaveAttribute("data-contenido", "TQ1.1.7.AAAA");
    expect(within(vigente).getByText("Cambia en 4:00")).toBeInTheDocument();
    expect(qrDe(devuelta)).toBeNull();
    expect(within(devuelta).getByText("Ticket #102")).toBeInTheDocument();
  });

  test("si falla la consulta muestra el aviso y reintenta", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])], { 1: detalleEvento(1, "Noche de Jazz") });
    simularQr((n) =>
      n === 1 ? HttpResponse.json({ detail: "falla" }, { status: 503 }) : HttpResponse.json(respuestaQr({ 1: "TQ1.1.7.BBBB" })),
    );
    const { user } = renderEn("/compras");

    expect(await screen.findByText("No pudimos cargar el QR")).toBeInTheDocument();
    expect(screen.getByText("Noche de Jazz")).toBeInTheDocument();
    expect(qrDe(entradas()[0])).toBeNull();

    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.7.BBBB"));
    expect(screen.queryByText("No pudimos cargar el QR")).not.toBeInTheDocument();
  });

  test("una entrada con devolución aprobada se ve anulada y sin QR aunque la consulta todavía la incluya", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1, { devolucion: { id: 5, estado: "aprobada" } }), ticket(2)])], { 1: detalleEvento(1, "Noche de Jazz") });
    simularQr(() => HttpResponse.json(respuestaQr({ 1: "TQ1.1.7.AAAA", 2: "TQ1.2.7.BBBB" })));
    renderEn("/compras");

    await waitFor(() => expect(qrDe(entradas()[1])).toHaveAttribute("data-contenido", "TQ1.2.7.BBBB"));
    const devuelta = entradas()[0];
    expect(devuelta.querySelector(".entrada")).toHaveClass("anulada");
    expect(qrDe(devuelta)).toBeNull();
  });

  test("un 404 de la consulta se trata como error", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    simularQr(() => HttpResponse.json({ detail: "Not Found" }, { status: 404 }));
    renderEn("/compras");
    expect(await screen.findByText("No pudimos cargar el QR")).toBeInTheDocument();
  });

  test("sin compras no pide códigos", async () => {
    iniciarSesion();
    simular([]);
    const llamadas = simularQr(() => HttpResponse.json(respuestaQr({})));
    renderEn("/compras");
    expect(await screen.findByText("Todavía no compraste entradas.")).toBeInTheDocument();
    expect(llamadas.n).toBe(0);
  });
});

describe("renovación del QR", () => {
  beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }));
  afterEach(() => vi.useRealTimers());

  const venceEn = (n) => `2026-12-20T21:${String(5 * n).padStart(2, "0")}:00Z`;

  test("la cuenta regresiva baja cada segundo", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    simularQr(() => HttpResponse.json(respuestaQr({ 1: "TQ1.1.7.AAAA" }, 240)));
    renderEn("/compras");
    expect(await screen.findByText("Cambia en 4:00")).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(1000);
    expect(await screen.findByText("Cambia en 3:59")).toBeInTheDocument();
  });

  test("al vencer hace una sola consulta y cambian todos los QR", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1), ticket(2), ticket(3)])]);
    const llamadas = simularQr((n) =>
      HttpResponse.json(respuestaQr({ 1: `TQ1.1.${n}.X`, 2: `TQ1.2.${n}.X`, 3: `TQ1.3.${n}.X` }, 5, venceEn(n))),
    );
    renderEn("/compras");
    await waitFor(() => expect(qrDe(entradas()[2])).toHaveAttribute("data-contenido", "TQ1.3.1.X"));

    await vi.advanceTimersByTimeAsync(6000);
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.2.X"));
    expect(qrDe(entradas()[1])).toHaveAttribute("data-contenido", "TQ1.2.2.X");
    expect(qrDe(entradas()[2])).toHaveAttribute("data-contenido", "TQ1.3.2.X");
    expect(llamadas.n).toBe(2);
  });

  test("si la renovación trae el mismo vencimiento reintenta a los 2 segundos", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    const llamadas = simularQr((n) =>
      HttpResponse.json(respuestaQr({ 1: `TQ1.1.${n}.X` }, n === 2 ? 0 : 5, n <= 2 ? venceEn(1) : venceEn(2))),
    );
    renderEn("/compras");
    await waitFor(() => expect(llamadas.n).toBe(1));

    await vi.advanceTimersByTimeAsync(6000);
    await waitFor(() => expect(llamadas.n).toBe(2));
    await vi.advanceTimersByTimeAsync(2000);
    await waitFor(() => expect(llamadas.n).toBe(3));
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.3.X"));
  });

  test("si falla la renovación conserva el último QR y reintenta solo", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    const llamadas = simularQr((n) =>
      n === 2
        ? HttpResponse.json({ detail: "falla" }, { status: 503 })
        : HttpResponse.json(respuestaQr({ 1: `TQ1.1.${n}.X` }, 5, venceEn(n))),
    );
    renderEn("/compras");
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.1.X"));

    await vi.advanceTimersByTimeAsync(6000);
    await waitFor(() => expect(llamadas.n).toBe(2));
    expect(within(entradas()[0]).getByText("Actualizando…")).toBeInTheDocument();
    expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.1.X");
    expect(screen.queryByText("No pudimos cargar el QR")).not.toBeInTheDocument();

    await vi.advanceTimersByTimeAsync(2000);
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.3.X"));
  });

  test("si falla la primera consulta reintenta solo, cada vez más espaciado", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    const llamadas = simularQr((n) =>
      n <= 3 ? HttpResponse.json({ detail: "falla" }, { status: 503 }) : HttpResponse.json(respuestaQr({ 1: "TQ1.1.4.X" })),
    );
    renderEn("/compras");
    expect(await screen.findByText("No pudimos cargar el QR")).toBeInTheDocument();

    await vi.advanceTimersByTimeAsync(2000);
    await waitFor(() => expect(llamadas.n).toBe(2));
    await vi.advanceTimersByTimeAsync(2000);
    expect(llamadas.n).toBe(2);
    await vi.advanceTimersByTimeAsync(2000);
    await waitFor(() => expect(llamadas.n).toBe(3));
    await vi.advanceTimersByTimeAsync(8000);
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.4.X"));
    expect(screen.queryByText("No pudimos cargar el QR")).not.toBeInTheDocument();
  });

  test("con la red caída los reintentos se espacian hasta 30 segundos como máximo", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    const llamadas = simularQr(() => HttpResponse.json({ detail: "falla" }, { status: 503 }));
    renderEn("/compras");
    await waitFor(() => expect(llamadas.n).toBe(1));

    await vi.advanceTimersByTimeAsync(2000 + 4000 + 8000 + 16000);
    await waitFor(() => expect(llamadas.n).toBe(5));
    await vi.advanceTimersByTimeAsync(29000);
    expect(llamadas.n).toBe(5);
    await vi.advanceTimersByTimeAsync(1000);
    await waitFor(() => expect(llamadas.n).toBe(6));
    await vi.advanceTimersByTimeAsync(30000);
    await waitFor(() => expect(llamadas.n).toBe(7));
  });

  test("al recuperar la conexión pide los códigos enseguida", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    const llamadas = simularQr((n) =>
      n === 1 ? HttpResponse.json({ detail: "falla" }, { status: 503 }) : HttpResponse.json(respuestaQr({ 1: "TQ1.1.2.X" })),
    );
    renderEn("/compras");
    expect(await screen.findByText("No pudimos cargar el QR")).toBeInTheDocument();

    window.dispatchEvent(new Event("online"));
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.2.X"));
    expect(llamadas.n).toBe(2);
  });

  test("al volver a la pestaña pide los códigos enseguida", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    const llamadas = simularQr((n) => HttpResponse.json(respuestaQr({ 1: `TQ1.1.${n}.X` }, 240)));
    renderEn("/compras");
    await waitFor(() => expect(llamadas.n).toBe(1));

    document.dispatchEvent(new Event("visibilitychange"));
    await waitFor(() => expect(qrDe(entradas()[0])).toHaveAttribute("data-contenido", "TQ1.1.2.X"));
    expect(llamadas.n).toBe(2);
  });

  test("al salir de la pantalla deja de pedir códigos", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])]);
    const llamadas = simularQr(() => HttpResponse.json(respuestaQr({ 1: "TQ1.1.1.X" }, 5)));
    const { unmount } = renderEn("/compras");
    await waitFor(() => expect(llamadas.n).toBe(1));

    unmount();
    await vi.advanceTimersByTimeAsync(20000);
    expect(llamadas.n).toBe(1);
  });
});

describe("QR ampliado", () => {
  test("se abre al tocar el QR y se cierra con «Cerrar», devolviendo el foco", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])], { 1: detalleEvento(1, "Noche de Jazz") });
    simularQr(() => HttpResponse.json(respuestaQr({ 1: "TQ1.1.7.AAAA" })));
    const { user } = renderEn("/compras");

    const boton = await screen.findByRole("button", { name: "Ampliar QR de la entrada Asiento A-1 de Noche de Jazz" });
    await user.click(boton);
    const dialogo = screen.getByRole("dialog");
    expect(dialogo).toHaveAttribute("open");
    expect(within(dialogo).getByText("Noche de Jazz")).toBeInTheDocument();
    expect(within(dialogo).getByText("Asiento A-1")).toBeInTheDocument();
    expect(within(dialogo).getByText("Cambia en 4:00")).toBeInTheDocument();
    expect(qrDe(dialogo)).toHaveAttribute("data-contenido", "TQ1.1.7.AAAA");

    await user.click(within(dialogo).getByRole("button", { name: "Cerrar" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(boton).toHaveFocus();
  });

  test("se abre con el teclado y se cierra con Escape", async () => {
    iniciarSesion();
    simular([orden(9, [ticket(1)])], { 1: detalleEvento(1, "Noche de Jazz") });
    simularQr(() => HttpResponse.json(respuestaQr({ 1: "TQ1.1.7.AAAA" })));
    const { user } = renderEn("/compras");

    const boton = await screen.findByRole("button", { name: /Ampliar QR de la entrada/ });
    boton.focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(boton).toHaveFocus();
  });

  test("el QR ampliado se renueva sin cerrarse", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      iniciarSesion();
      simular([orden(9, [ticket(1)])]);
      simularQr((n) => HttpResponse.json(respuestaQr({ 1: `TQ1.1.${n}.X` }, 5, `2026-12-20T21:0${n}:00Z`)));
      renderEn("/compras");

      fireEvent.click(await screen.findByRole("button", { name: /Ampliar QR de la entrada/ }));
      const dialogo = screen.getByRole("dialog");
      expect(qrDe(dialogo)).toHaveAttribute("data-contenido", "TQ1.1.1.X");

      await vi.advanceTimersByTimeAsync(6000);
      await waitFor(() => expect(qrDe(dialogo)).toHaveAttribute("data-contenido", "TQ1.1.2.X"));
      expect(screen.getByRole("dialog")).toBe(dialogo);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("historial de compras", () => {
  test("lista las órdenes pagadas con sus tickets", async () => {
    iniciarSesion();
    server.use(
      http.get(`${API}/api/ventas/compras`, () =>
        HttpResponse.json([
          {
            id: 9, reserva_id: 55, total: 3000, created_at: "2026-11-07T20:00:00Z",
            tickets: [
              {
                orden_item_id: 501, ticket_id: 101, evento_id: 1, zona_id: 10, tipo_zona: "numerada",
                fila: "A", numero: 1, precio: 1500, evento_fecha_inicio: "2026-12-20T21:00:00Z",
                evento_cancelado: false, evento_estado: "activo", devolucion: null,
              },
              {
                orden_item_id: 502, ticket_id: 102, evento_id: 1, zona_id: 10, tipo_zona: "numerada",
                fila: "A", numero: 2, precio: 1500, evento_fecha_inicio: "2026-12-20T21:00:00Z",
                evento_cancelado: false, evento_estado: "activo", devolucion: null,
              },
            ],
          },
        ]),
      ),
    );
    renderEn("/compras");
    expect(await screen.findByRole("heading", { name: "Orden #9" })).toBeInTheDocument();
    expect(screen.getByText("Asiento A-2 · $1500")).toBeInTheDocument();
    expect(screen.getByText("Total: $3000")).toBeInTheDocument();
  });

  test("permite solicitar devolución y refleja el estado pendiente", async () => {
    iniciarSesion();
    let estadoDev = null;
    let bodyEnviado = null;
    server.use(
      http.get(`${API}/api/ventas/compras`, () =>
        HttpResponse.json([
          {
            id: 10, reserva_id: 60, total: 800, created_at: "2026-11-07T20:00:00Z",
            tickets: [
              {
                orden_item_id: 601, ticket_id: 201, evento_id: 1, zona_id: 20, tipo_zona: "general",
                fila: null, numero: null, precio: 800, evento_fecha_inicio: "2026-12-20T21:00:00Z",
                evento_cancelado: false, evento_estado: "activo", devolucion: estadoDev,
              },
            ],
          },
        ]),
      ),
      http.post(`${API}/api/ventas/devoluciones`, async ({ request }) => {
        bodyEnviado = await request.json();
        estadoDev = { id: 77, estado: "pendiente", motivo: bodyEnviado.motivo, nota_resolucion: null };
        return HttpResponse.json(estadoDev, { status: 201 });
      }),
    );

    const { user } = renderEn("/compras");
    await user.click(await screen.findByRole("button", { name: "Solicitar devolución" }));
    await user.type(screen.getByLabelText("Motivo (opcional)"), "No puedo ir");
    await user.click(screen.getByRole("button", { name: "Confirmar devolución" }));

    expect(await screen.findByText("Devolución pendiente")).toBeInTheDocument();
    expect(bodyEnviado).toEqual({ orden_item_id: 601, motivo: "No puedo ir" });
    expect(screen.queryByRole("button", { name: "Solicitar devolución" })).not.toBeInTheDocument();
  });

  test("sin insignias de estado del evento: finalizado sin botón de devolución y cancelado con botón habilitado", async () => {
    iniciarSesion();
    server.use(
      http.get(`${API}/api/ventas/compras`, () =>
        HttpResponse.json([
          {
            id: 11, reserva_id: 61, total: 2300, created_at: "2026-11-07T20:00:00Z",
            tickets: [
              {
                orden_item_id: 701, ticket_id: 301, evento_id: 2, zona_id: 10, tipo_zona: "numerada",
                fila: "B", numero: 1, precio: 1500, evento_fecha_inicio: "2025-01-01T20:00:00Z",
                evento_cancelado: false, evento_estado: "finalizado", devolucion: null,
              },
              {
                orden_item_id: 702, ticket_id: 302, evento_id: 3, zona_id: 20, tipo_zona: "general",
                fila: null, numero: null, precio: 800, evento_fecha_inicio: "2025-01-01T20:00:00Z",
                evento_cancelado: true, evento_estado: "cancelado",
                devolucion: { id: 88, estado: "rechazada", motivo: "m", nota_resolucion: "Reenviar" },
              },
            ],
          },
        ]),
      ),
    );

    renderEn("/compras");
    expect(await screen.findByText("Devolución rechazada")).toBeInTheDocument();
    expect(screen.queryByText(/Evento finalizado/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Evento cancelado/)).not.toBeInTheDocument();
    expect(screen.getByText("(Reenviar)")).toBeInTheDocument();
    // Solo el ticket del evento cancelado (con devolucion rechazada) puede solicitar devolucion.
    expect(screen.getAllByRole("button", { name: "Solicitar devolución" })).toHaveLength(1);
  });

  test("sin compras", async () => {
    iniciarSesion();
    server.use(http.get(`${API}/api/ventas/compras`, () => HttpResponse.json([])));
    renderEn("/compras");
    expect(await screen.findByText("Todavía no compraste entradas.")).toBeInTheDocument();
  });

  test("sin sesión redirige al login", async () => {
    renderEn("/compras");
    expect(await screen.findByRole("heading", { name: "Ingresar" })).toBeInTheDocument();
  });
});
