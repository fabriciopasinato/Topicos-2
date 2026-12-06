import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { API, server } from "../test/server.js";
import { DISPONIBILIDAD, EVENTO, iniciarSesion, renderEn } from "../test/utilidades.jsx";

function eventoYDisponibilidad(disponibilidad = DISPONIBILIDAD) {
  server.use(
    http.get(`${API}/api/eventos/1`, () => HttpResponse.json(EVENTO)),
    http.get(`${API}/api/ventas/eventos/1/disponibilidad`, () => HttpResponse.json(disponibilidad)),
  );
}

describe("cartelera y detalle", () => {
  test("la cartelera lista los eventos publicados", async () => {
    server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json([EVENTO])));
    renderEn("/");
    const enlace = await screen.findByRole("link", { name: "Recital de prueba" });
    expect(enlace).toHaveAttribute("href", "/eventos/1");
    expect(screen.getByText("Estadio Central")).toBeInTheDocument();
  });

  test("cartelera vacía", async () => {
    server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json([])));
    renderEn("/");
    expect(await screen.findByText("No hay eventos publicados por ahora.")).toBeInTheDocument();
  });

  test("el detalle muestra la disponibilidad que informa ventas", async () => {
    eventoYDisponibilidad();
    renderEn("/eventos/1");
    expect(await screen.findByRole("heading", { name: "Recital de prueba" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Asiento A-1" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Asiento A-3 no disponible" })).toBeDisabled();
    expect(screen.getByText(/10 disponibles/)).toBeInTheDocument();
  });
});

describe("reserva", () => {
  test("reserva de asientos elegidos con Idempotency-Key y paso al pago", async () => {
    iniciarSesion();
    eventoYDisponibilidad();
    let recibido = null;
    server.use(
      http.post(`${API}/api/ventas/reservas`, async ({ request }) => {
        recibido = { body: await request.json(), clave: request.headers.get("Idempotency-Key") };
        return HttpResponse.json({ id: 55 }, { status: 201 });
      }),
      http.get(`${API}/api/ventas/reservas/55`, () =>
        HttpResponse.json({ id: 55, evento_id: 1, estado: "activa", total: 0, tickets: [],
                            hasta: new Date(Date.now() + 300_000).toISOString() }),
      ),
    );
    const { user } = renderEn("/eventos/1");
    await user.click(await screen.findByRole("button", { name: "Asiento A-1" }));
    await user.click(screen.getByRole("button", { name: "Asiento A-2" }));
    await user.clear(screen.getByLabelText("Cantidad para Campo"));
    await user.type(screen.getByLabelText("Cantidad para Campo"), "2");
    await user.click(screen.getByRole("button", { name: "Reservar (4)" }));

    expect(await screen.findByRole("heading", { name: "Tu reserva" })).toBeInTheDocument();
    expect(recibido.body).toEqual({ evento_id: 1, asientos: [101, 102], generales: [{ zona_id: 20, cantidad: 2 }] });
    expect(recibido.clave).toBeTruthy();
  });

  test("un reintento reenvía la misma Idempotency-Key", async () => {
    iniciarSesion();
    eventoYDisponibilidad();
    const claves = [];
    server.use(
      http.post(`${API}/api/ventas/reservas`, ({ request }) => {
        claves.push(request.headers.get("Idempotency-Key"));
        return claves.length === 1
          ? HttpResponse.error() // falla de red
          : HttpResponse.json({ id: 56 }, { status: 201 });
      }),
      http.get(`${API}/api/ventas/reservas/56`, () =>
        HttpResponse.json({ id: 56, evento_id: 1, estado: "activa", total: 0, tickets: [],
                            hasta: new Date(Date.now() + 300_000).toISOString() }),
      ),
    );
    const { user } = renderEn("/eventos/1");
    await user.click(await screen.findByRole("button", { name: "Asiento A-1" }));
    await user.click(screen.getByRole("button", { name: "Reservar (1)" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo conectar");
    await user.click(screen.getByRole("button", { name: "Reservar (1)" }));

    await screen.findByRole("heading", { name: "Tu reserva" });
    expect(claves).toHaveLength(2);
    expect(claves[0]).toBe(claves[1]);
  });

  test("asiento tomado por otro (409) avisa y refresca la disponibilidad", async () => {
    iniciarSesion();
    let consultas = 0;
    server.use(
      http.get(`${API}/api/eventos/1`, () => HttpResponse.json(EVENTO)),
      http.get(`${API}/api/ventas/eventos/1/disponibilidad`, () => {
        consultas += 1;
        if (consultas === 1) return HttpResponse.json(DISPONIBILIDAD);
        const actualizada = structuredClone(DISPONIBILIDAD);
        actualizada.zonas[0].asientos[0].disponible = false;
        return HttpResponse.json(actualizada);
      }),
      http.post(`${API}/api/ventas/reservas`, () =>
        HttpResponse.json({ detail: "asientos no disponibles: A-1" }, { status: 409 }),
      ),
    );
    const { user } = renderEn("/eventos/1");
    await user.click(await screen.findByRole("button", { name: "Asiento A-1" }));
    await user.click(screen.getByRole("button", { name: "Reservar (1)" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("A-1");
    expect(await screen.findByRole("button", { name: "Asiento A-1 no disponible" })).toBeDisabled();
    expect(consultas).toBe(2);
  });

  test("más tickets que el máximo (422) muestra el motivo", async () => {
    iniciarSesion();
    eventoYDisponibilidad();
    server.use(
      http.post(`${API}/api/ventas/reservas`, () =>
        HttpResponse.json({ detail: "una reserva admite como maximo 10 tickets" }, { status: 422 }),
      ),
    );
    const { user } = renderEn("/eventos/1");
    await user.clear(await screen.findByLabelText("Cantidad para Campo"));
    await user.type(screen.getByLabelText("Cantidad para Campo"), "10");
    await user.click(screen.getByRole("button", { name: "Asiento A-1" }));
    await user.click(screen.getByRole("button", { name: "Reservar (11)" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("10 tickets");
  });

  test("sin sesión, reservar lleva al login", async () => {
    eventoYDisponibilidad();
    const { user } = renderEn("/eventos/1");
    await user.click(await screen.findByRole("button", { name: "Asiento A-1" }));
    await user.click(screen.getByRole("button", { name: "Reservar (1)" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Ingresá para reservar.");
    expect(within(screen.getByRole("main")).getByRole("heading", { name: "Ingresar" })).toBeInTheDocument();
  });
});

describe("6.5 filtros de la cartelera y clasificacion", () => {
  function cartelera(eventos = [EVENTO]) {
    const consultas = [];
    server.use(
      http.get(`${API}/api/eventos`, ({ request }) => {
        consultas.push(new URL(request.url).searchParams);
        return HttpResponse.json(eventos);
      }),
    );
    return consultas;
  }

  test("la tarjeta muestra tipo, organizador y participantes", async () => {
    cartelera();
    renderEn("/");
    expect(await screen.findByText("Recital · DF Entertainment · Los Piojos")).toBeInTheDocument();
  });

  test("filtra por categoría", async () => {
    const consultas = cartelera();
    const { user } = renderEn("/");
    await screen.findByRole("link", { name: "Recital de prueba" });
    await user.selectOptions(screen.getByLabelText("Categoría"), "teatro");
    await waitFor(() => expect(consultas.at(-1).get("tipo")).toBe("teatro"));
  });

  test("filtra por rango de fechas (inicio y fin del dia)", async () => {
    const consultas = cartelera();
    renderEn("/");
    await screen.findByRole("link", { name: "Recital de prueba" });
    fireEvent.change(screen.getByLabelText("Desde"), { target: { value: "2030-12-01" } });
    fireEvent.change(screen.getByLabelText("Hasta"), { target: { value: "2030-12-31" } });
    await waitFor(() => {
      const ultima = consultas.at(-1);
      expect(ultima.get("desde")).toBe(new Date("2030-12-01T00:00:00").toISOString());
      expect(ultima.get("hasta")).toBe(new Date("2030-12-31T23:59:59").toISOString());
    });
  });

  test("un filtro rechazado (422) se informa", async () => {
    server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json({ detail: [] }, { status: 422 })));
    renderEn("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("Revisá los filtros");
  });

  test("el detalle muestra la clasificacion y la descripcion", async () => {
    eventoYDisponibilidad();
    server.use(http.get(`${API}/api/eventos/1`, () => HttpResponse.json({ ...EVENTO, descripcion: "Vuelta a los escenarios" })));
    renderEn("/eventos/1");
    expect(await screen.findByText("Recital · DF Entertainment · Los Piojos")).toBeInTheDocument();
    expect(screen.getByText("Vuelta a los escenarios")).toBeInTheDocument();
  });

  test.each([
    ["cancelado", "Este evento fue cancelado."],
    ["finalizado", "Este evento ya comenzó: la venta está cerrada."],
  ])("un evento %s avisa y no ofrece reservar", async (estado, aviso) => {
    eventoYDisponibilidad();
    server.use(http.get(`${API}/api/eventos/1`, () => HttpResponse.json({ ...EVENTO, estado })));
    renderEn("/eventos/1");
    expect(await screen.findByText(aviso)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Reservar/ })).not.toBeInTheDocument();
  });
});

describe("relacionados", () => {
  const RELACIONADOS = [
    { evento_id: 2, nombre: "Otro recital", fecha: "2026-12-21T21:00:00Z", tipo: "recital", tipo_nombre: "Recital",
      generos: [], participantes: [], recinto: "Estadio", localidad: "La Plata", provincia: "Buenos Aires",
      estado_venta: "ultimas", puntaje: 0.8 },
    { evento_id: 3, nombre: "Una obra", fecha: "2026-12-22T21:00:00Z", tipo: "teatro", tipo_nombre: "Teatro",
      generos: [], participantes: [], recinto: "Teatro", localidad: "Berisso", provincia: "Buenos Aires",
      estado_venta: "disponible", puntaje: 0.5 },
  ];

  test("se muestran y llevan a su detalle", async () => {
    eventoYDisponibilidad();
    server.use(http.get(`${API}/api/descubrimiento/eventos/1/relacionados`, () => HttpResponse.json(RELACIONADOS)));
    renderEn("/eventos/1");
    const seccion = await screen.findByRole("region", { name: "Relacionados" });
    expect(within(seccion).getByRole("link", { name: "Otro recital" })).toHaveAttribute("href", "/eventos/2");
    expect(within(seccion).getByRole("link", { name: "Una obra" })).toHaveAttribute("href", "/eventos/3");
    expect(within(seccion).getByText("Últimas entradas")).toBeInTheDocument();
  });

  test("con descubrimiento caido el evento se ve normal, sin la seccion", async () => {
    eventoYDisponibilidad();
    let pedidos = 0;
    server.use(
      http.get(`${API}/api/descubrimiento/eventos/1/relacionados`, () => {
        pedidos += 1;
        return HttpResponse.json({ detail: "no disponible" }, { status: 503 });
      }),
    );
    renderEn("/eventos/1");
    expect(await screen.findByRole("heading", { name: "Recital de prueba" })).toBeInTheDocument();
    await waitFor(() => expect(pedidos).toBe(1));
    expect(screen.getByRole("button", { name: "Asiento A-1" })).toBeEnabled();
    expect(screen.queryByRole("region", { name: "Relacionados" })).not.toBeInTheDocument();
  });

  test("sin relacionados no hay seccion", async () => {
    eventoYDisponibilidad();
    renderEn("/eventos/1");
    expect(await screen.findByRole("heading", { name: "Recital de prueba" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Relacionados" })).not.toBeInTheDocument();
  });

  test("la tarjeta de la cartelera muestra generos y localidad", async () => {
    server.use(
      http.get(`${API}/api/eventos`, () =>
        HttpResponse.json([{ ...EVENTO, generos: [{ codigo: "rock", nombre: "Rock" }],
                             recinto: { ...EVENTO.recinto, localidad: "La Plata", provincia: "Buenos Aires" } }]),
      ),
    );
    renderEn("/");
    expect(await screen.findByText("Recital · Rock · DF Entertainment · Los Piojos")).toBeInTheDocument();
    expect(screen.getByText("Estadio Central · La Plata")).toBeInTheDocument();
  });
});
