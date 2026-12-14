import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { API, server } from "../test/server.js";
import { DISPONIBILIDAD, EVENTO, iniciarSesion, renderEn } from "../test/utilidades.jsx";

const RECOMENDADO = {
  evento_id: 7, nombre: "Noche de Rock", fecha: "2026-12-20T21:00:00Z", tipo: "recital", tipo_nombre: "Recital",
  generos: [{ codigo: "rock", nombre: "Rock" }], participantes: [], recinto: "Estadio", localidad: "La Plata",
  provincia: "Buenos Aires", estado_venta: "ultimas", puntaje: 0.9,
  motivo: "Porque compraste entradas para Rock en el Estadio",
};

function cartelera() {
  server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json([EVENTO])));
}

function contarParaVos(respuesta) {
  const pedidos = { n: 0 };
  server.use(
    http.get(`${API}/api/descubrimiento/para-vos`, () => {
      pedidos.n += 1;
      return respuesta();
    }),
  );
  return pedidos;
}

describe("«Para vos» en la cartelera (5.1)", () => {
  test("el cliente con recomendaciones ve la sección arriba, con el motivo", async () => {
    iniciarSesion();
    cartelera();
    contarParaVos(() => HttpResponse.json({ personalizado: true, eventos: [RECOMENDADO] }));
    renderEn("/");
    const seccion = await screen.findByRole("region", { name: "Para vos" });
    expect(within(seccion).getByRole("link", { name: "Noche de Rock" })).toHaveAttribute("href", "/eventos/7");
    expect(within(seccion).getByText("Porque compraste entradas para Rock en el Estadio")).toBeInTheDocument();
    expect(within(seccion).getByText("Últimas entradas")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Recital de prueba" })).toBeInTheDocument();
  });

  test("un cliente nuevo no ve la sección", async () => {
    iniciarSesion();
    cartelera();
    const pedidos = contarParaVos(() => HttpResponse.json({ personalizado: false, eventos: [] }));
    renderEn("/");
    await screen.findByRole("link", { name: "Recital de prueba" });
    await waitFor(() => expect(pedidos.n).toBe(1));
    expect(screen.queryByRole("region", { name: "Para vos" })).not.toBeInTheDocument();
  });

  test("sin sesión ni siquiera se pide", async () => {
    cartelera();
    const pedidos = contarParaVos(() => HttpResponse.json({ personalizado: true, eventos: [RECOMENDADO] }));
    renderEn("/");
    await screen.findByRole("link", { name: "Recital de prueba" });
    expect(pedidos.n).toBe(0);
    expect(screen.queryByRole("region", { name: "Para vos" })).not.toBeInTheDocument();
  });

  test("un owner no la pide", async () => {
    iniciarSesion("event_owner");
    cartelera();
    const pedidos = contarParaVos(() => HttpResponse.json({ personalizado: true, eventos: [RECOMENDADO] }));
    renderEn("/");
    await screen.findByRole("link", { name: "Recital de prueba" });
    expect(pedidos.n).toBe(0);
  });

  test("si el servicio falla, la cartelera se muestra igual y sin errores", async () => {
    iniciarSesion();
    cartelera();
    const pedidos = contarParaVos(() => HttpResponse.json({ detail: "x" }, { status: 503 }));
    renderEn("/");
    await screen.findByRole("link", { name: "Recital de prueba" });
    await waitFor(() => expect(pedidos.n).toBe(1));
    expect(screen.queryByRole("region", { name: "Para vos" })).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

function detalle(evento = EVENTO) {
  server.use(
    http.get(`${API}/api/eventos/1`, () => HttpResponse.json(evento)),
    http.get(`${API}/api/ventas/eventos/1/disponibilidad`, () => HttpResponse.json(DISPONIBILIDAD)),
  );
}

function contarVistas(status = 204) {
  const avisos = [];
  server.use(
    http.post(`${API}/api/descubrimiento/vistas`, async ({ request }) => {
      avisos.push(await request.json());
      return status === 204 ? new HttpResponse(null, { status }) : HttpResponse.json({ detail: "x" }, { status });
    }),
  );
  return avisos;
}

describe("aviso de vista en el detalle (5.2)", () => {
  test("se envía una vez por apertura", async () => {
    iniciarSesion();
    detalle();
    const avisos = contarVistas();
    renderEn("/eventos/1");
    await screen.findByRole("heading", { name: "Recital de prueba" });
    await waitFor(() => expect(avisos).toEqual([{ evento_id: 1 }]));
    await new Promise((r) => setTimeout(r, 50));
    expect(avisos).toHaveLength(1);
  });

  test("no se envía sin sesión ni para un borrador", async () => {
    detalle();
    const avisos = contarVistas();
    const { unmount } = renderEn("/eventos/1");
    await screen.findByRole("heading", { name: "Recital de prueba" });
    unmount();

    iniciarSesion("event_owner");
    detalle({ ...EVENTO, estado: "borrador" });
    renderEn("/eventos/1");
    await screen.findByRole("heading", { name: "Recital de prueba" });
    await new Promise((r) => setTimeout(r, 50));
    expect(avisos).toEqual([]);
  });

  test("un 503 no cambia el detalle", async () => {
    iniciarSesion();
    detalle();
    const avisos = contarVistas(503);
    renderEn("/eventos/1");
    await screen.findByRole("heading", { name: "Recital de prueba" });
    await waitFor(() => expect(avisos).toHaveLength(1));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Asiento A-1" })).toBeEnabled();
  });
});
