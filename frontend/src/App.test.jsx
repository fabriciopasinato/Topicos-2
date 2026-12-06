import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { expect, test, vi } from "vitest";
import { API, server } from "./test/server.js";
import { iniciarSesion, renderEn } from "./test/utilidades.jsx";

test("muestra el encabezado con el logo de Tik-quet, acceso a Buscar y la cartelera en la portada", async () => {
  server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json([])));
  renderEn("/");
  const marca = screen.getByRole("link", { name: "Tik-quet" });
  expect(marca).toHaveAttribute("href", "/");
  expect(within(marca).getByRole("img", { name: "Tik-quet" })).toHaveAttribute(
    "src",
    "/marca/logo/tikquet-logo-horizontal.svg",
  );
  expect(within(screen.getByRole("navigation")).getByRole("link", { name: "Buscar" })).toHaveAttribute(
    "href",
    "/buscar",
  );
  expect(await screen.findByRole("heading", { name: "Cartelera" })).toBeInTheDocument();
});

test("en cliente autenticado muestra una única barra de navegación con los enlaces del rol", async () => {
  server.use(
    http.get(`${API}/api/eventos`, () => HttpResponse.json([])),
    http.get(`${API}/api/descubrimiento/para-vos`, () => HttpResponse.json({ personalizado: false, eventos: [] })),
  );
  iniciarSesion("cliente");
  renderEn("/");
  const nav = screen.getByRole("navigation");
  expect(within(nav).getByRole("link", { name: "Mis compras" })).toHaveAttribute("href", "/compras");
  expect(within(nav).getByRole("link", { name: "Mi perfil" })).toHaveAttribute("href", "/perfil");
  expect(await screen.findByRole("heading", { name: "Cartelera" })).toBeInTheDocument();
});

test("en móvil muestra la barra inferior sin duplicar la región de navegación", async () => {
  const originalMatchMedia = window.matchMedia;
  window.matchMedia = vi.fn().mockImplementation((query) => ({
    matches: query === "(max-width: 720px)",
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  try {
    server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json([])));
    renderEn("/");
    const nav = screen.getByRole("navigation", { name: "Navegación principal" });
    expect(nav).toHaveClass("app-tabbar");
    expect(within(nav).getByRole("link", { name: "Buscar" })).toHaveAttribute("href", "/buscar");
    expect(await screen.findByRole("heading", { name: "Cartelera" })).toBeInTheDocument();
  } finally {
    window.matchMedia = originalMatchMedia;
  }
});

test("si el refresh falla, el login avisa que la sesión se cerró (11.6)", async () => {
  iniciarSesion();
  server.use(
    http.get(`${API}/api/ventas/compras`, () => HttpResponse.json({ detail: "x" }, { status: 401 })),
    http.post(`${API}/api/auth/refresh`, () => HttpResponse.json({ detail: "x" }, { status: 401 })),
  );
  renderEn("/compras");
  expect(await screen.findByText("Tu sesión se cerró. Volvé a ingresar.")).toBeInTheDocument();
});

test("un logout manual no muestra el aviso de sesión cerrada", async () => {
  server.use(http.get(`${API}/api/eventos`, () => HttpResponse.json([])));
  iniciarSesion();
  const { user } = renderEn("/");
  await user.click(screen.getByRole("button", { name: "Salir" }));
  expect(screen.queryByText("Tu sesión se cerró. Volvé a ingresar.")).not.toBeInTheDocument();
});
