import { render, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import AficheEvento, { MarcoEvento, claseAfiche } from "./AficheEvento.jsx";
import Campo from "./Campo.jsx";
import EstadoVenta from "./EstadoVenta.jsx";
import Mensaje from "./Mensaje.jsx";

describe("Componentes de identidad visual Tik-quet", () => {
  test("AficheEvento asigna composición determinista según categoría", () => {
    expect(claseAfiche("recital")).toBe("a1");
    expect(claseAfiche("teatro")).toBe("a2");
    expect(claseAfiche("deporte")).toBe("a3");
    expect(claseAfiche("festival")).toBe("a4");
    expect(claseAfiche("conferencia")).toBe("a5");
    expect(claseAfiche("otro")).toBe("");

    const { container } = render(
      <MarcoEvento tipo="festival" etiqueta="Festival" fecha="2027-02-05T19:00:00Z" />,
    );
    expect(container.querySelector(".afiche.a4")).toBeInTheDocument();
    expect(container.querySelector(".chip")).toHaveTextContent("Festival");
    expect(container.querySelector(".fecha")).toBeInTheDocument();
  });

  test("AficheEvento aplica estado gris cuando corresponde", () => {
    const { container } = render(<AficheEvento tipo="recital" gris />);
    expect(container.querySelector(".afiche.a1.gris")).toBeInTheDocument();
  });

  test("EstadoVenta usa chip aviso para ultimas y chip error para agotado", () => {
    const { rerender } = render(<EstadoVenta estado="ultimas" />);
    const ultimas = screen.getByText("Últimas entradas");
    expect(ultimas).toHaveClass("chip", "aviso", "etiqueta-ultimas");

    rerender(<EstadoVenta estado="agotado" />);
    const agotado = screen.getByText("Agotado");
    expect(agotado).toHaveClass("chip", "error", "etiqueta-agotado");

    rerender(<EstadoVenta estado="disponible" />);
    expect(screen.queryByText("Últimas entradas")).not.toBeInTheDocument();
    expect(screen.queryByText("Agotado")).not.toBeInTheDocument();
  });

  test("Campo y Mensaje mantienen roles accesibles y clases de marca", () => {
    render(
      <>
        <Campo label="DNI" nombre="dni" error="Formato inválido" value="123" onChange={() => {}} />
        <Mensaje tipo="info">Todo listo</Mensaje>
      </>,
    );
    expect(screen.getByLabelText("DNI")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Formato inválido");
    expect(screen.getByRole("status")).toHaveClass("mensaje", "mensaje-info", "info");
  });
});
