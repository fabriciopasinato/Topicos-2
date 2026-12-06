import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

export const API = "http://localhost:8000";

export const GENEROS = [
  { codigo: "cumbia", nombre: "Cumbia", tipos: ["recital", "festival"] },
  { codigo: "rock", nombre: "Rock", tipos: ["recital", "festival"] },
  { codigo: "drama", nombre: "Drama", tipos: ["teatro"] },
  { codigo: "comedia", nombre: "Comedia", tipos: ["teatro"] },
];

// Handlers por defecto: los catalogos que usan casi todas las pantallas, los
// relacionados del detalle (vacios) y «Para vos» sin senales. El resto lo registra
// cada test con server.use(...).
export const server = setupServer(
  http.get(`${API}/api/eventos/tipos`, () =>
    HttpResponse.json([
      { codigo: "recital", nombre: "Recital" },
      { codigo: "teatro", nombre: "Teatro" },
    ]),
  ),
  http.get(`${API}/api/eventos/generos`, ({ request }) => {
    const tipo = new URL(request.url).searchParams.get("tipo");
    return HttpResponse.json(tipo ? GENEROS.filter((g) => g.tipos.includes(tipo)) : GENEROS);
  }),
  http.get(`${API}/api/descubrimiento/eventos/:id/relacionados`, () => HttpResponse.json([])),
  http.get(`${API}/api/descubrimiento/para-vos`, () => HttpResponse.json({ personalizado: false, eventos: [] })),
  http.post(`${API}/api/descubrimiento/vistas`, () => new HttpResponse(null, { status: 204 })),
  http.get(`${API}/api/descubrimiento/historial`, () =>
    HttpResponse.json({ vistas: 0, busquedas: 0, ultimas_vistas: [], ultimas_busquedas: [] }),
  ),
);
