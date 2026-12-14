import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { API, server } from "../test/server.js";
import { renderEn } from "../test/utilidades.jsx";

const INTERPRETACION = {
  texto: "",
  localidad: "La Plata",
  cuando: "hoy",
  fecha: null,
  desde: "2026-12-10T00:00:00-03:00",
  hasta: "2026-12-11T00:00:00-03:00",
  tipos: [
    { codigo: "recital", nombre: "Recital" },
    { codigo: "festival", nombre: "Festival" },
  ],
  generos: [{ codigo: "cumbia", nombre: "Cumbia" }],
  tipos_deducidos: true,
};

function resultado(id, nombre, estado_venta = "disponible") {
  return {
    evento_id: id, nombre, fecha: "2026-12-10T21:00:00-03:00", tipo: "recital", tipo_nombre: "Recital",
    generos: [{ codigo: "cumbia", nombre: "Cumbia" }], participantes: [], recinto: "Estadio", localidad: "La Plata",
    provincia: "Buenos Aires", estado_venta, puntaje: 0.9,
  };
}

/** Registra la busqueda y devuelve las consultas recibidas. */
function busqueda(respuesta) {
  const consultas = [];
  server.use(
    http.get(`${API}/api/descubrimiento/buscar`, ({ request }) => {
      const params = new URL(request.url).searchParams;
      consultas.push(params);
      return typeof respuesta === "function" ? respuesta(params) : HttpResponse.json(respuesta);
    }),
  );
  return consultas;
}

describe("busqueda en lenguaje natural", () => {
  test("desde la cartelera lleva a /buscar con el texto", async () => {
    server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json([])));
    const consultas = busqueda({ interpretacion: INTERPRETACION, interpretacion_por: "llm", resultados: [] });
    const { user } = renderEn("/");
    await user.type(await screen.findByRole("searchbox", { name: "Buscar eventos" }), "cumbia hoy en La Plata");
    await user.click(screen.getByRole("button", { name: "Buscar" }));
    expect(await screen.findByRole("heading", { name: "Buscar" })).toBeInTheDocument();
    await waitFor(() => expect(consultas[0].get("q")).toBe("cumbia hoy en La Plata"));
  });

  test("muestra la interpretacion como filtros, con la categoria deducida", async () => {
    busqueda({ interpretacion: INTERPRETACION, interpretacion_por: "llm", resultados: [resultado(1, "La Delio Valdez")] });
    renderEn("/buscar?q=cumbia%20hoy%20en%20La%20Plata");
    const filtros = await screen.findByRole("list", { name: "Filtros de la búsqueda" });
    for (const texto of ["La Plata", "hoy", "Cumbia", "Recital", "Festival"]) {
      expect(filtros).toHaveTextContent(texto);
      expect(screen.getByRole("button", { name: `Quitar ${texto}` })).toBeInTheDocument();
    }
    expect(screen.getByRole("link", { name: "La Delio Valdez" })).toHaveAttribute("href", "/eventos/1");
  });

  test("quitar un filtro vuelve a buscar con los que quedan, sin interpretar", async () => {
    const consultas = busqueda((params) =>
      HttpResponse.json({
        interpretacion: params.get("interpretar") === "false"
          ? { ...INTERPRETACION, localidad: null, tipos: INTERPRETACION.tipos, tipos_deducidos: false }
          : INTERPRETACION,
        interpretacion_por: params.get("interpretar") === "false" ? "explicita" : "llm",
        resultados: [],
      }),
    );
    const { user } = renderEn("/buscar?q=cumbia%20hoy%20en%20La%20Plata");
    await user.click(await screen.findByRole("button", { name: "Quitar La Plata" }));

    await waitFor(() => expect(consultas).toHaveLength(2));
    const segunda = consultas[1];
    expect(segunda.get("interpretar")).toBe("false");
    expect(segunda.get("q")).toBe("cumbia hoy en La Plata");
    expect(segunda.get("localidad")).toBeNull();
    expect(segunda.get("cuando")).toBe("hoy");
    expect(segunda.get("desde")).toBe(INTERPRETACION.desde);
    expect(segunda.getAll("generos")).toEqual(["cumbia"]);
    expect(segunda.getAll("tipos")).toEqual(["recital", "festival"]);
    expect(await screen.findByRole("button", { name: "Quitar hoy" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Quitar La Plata" })).not.toBeInTheDocument();
  });

  test("quitar la fecha saca el rango completo", async () => {
    const consultas = busqueda({ interpretacion: INTERPRETACION, interpretacion_por: "llm", resultados: [] });
    const { user } = renderEn("/buscar?q=cumbia%20hoy");
    await user.click(await screen.findByRole("button", { name: "Quitar hoy" }));
    await waitFor(() => expect(consultas).toHaveLength(2));
    for (const campo of ["cuando", "desde", "hasta"]) expect(consultas[1].get(campo)).toBeNull();
    expect(consultas[1].get("localidad")).toBe("La Plata");
  });

  test("etiquetas de disponibilidad", async () => {
    busqueda({
      interpretacion: INTERPRETACION, interpretacion_por: "llm",
      resultados: [resultado(1, "Pocas entradas", "ultimas"), resultado(2, "Hay lugar"), resultado(3, "Sin entradas", "agotado")],
    });
    renderEn("/buscar?q=cumbia");
    expect(await screen.findByText("Últimas entradas")).toHaveClass("chip", "aviso");
    expect(screen.getByText("Agotado")).toHaveClass("chip", "error");
    const nombres = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(nombres).toEqual(["Pocas entradas", "Hay lugar", "Sin entradas"]);
  });

  test("busqueda sin resultados", async () => {
    busqueda({ interpretacion: { ...INTERPRETACION, localidad: "Rosario" }, interpretacion_por: "diccionario", resultados: [] });
    renderEn("/buscar?q=teatro%20en%20rosario");
    expect(await screen.findByText(/No encontramos eventos para esta búsqueda/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Quitar Rosario" })).toBeInTheDocument();
  });

  test("con descubrimiento caido se avisa", async () => {
    busqueda(() => HttpResponse.json({ detail: "el servicio 'descubrimiento' no esta disponible" }, { status: 503 }));
    renderEn("/buscar?q=rock");
    expect(await screen.findByRole("alert")).toHaveTextContent("La búsqueda no está disponible en este momento.");
  });
});
