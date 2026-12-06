/*
 * Marco comun de los mockups de Tik-quet.
 * Cada pantalla declara en <body>:
 *   data-rol="publico|cliente|owner|admin"   rol que la ve
 *   data-actual="cartelera|compras|..."      item de navegacion activo
 *   data-titulo="Cliente · Mis compras"      texto de la franja de mockup
 * y este script agrega la franja de mockup, el encabezado de la app y la
 * barra inferior del celular. No es codigo de la app: solo arma el prototipo.
 */
(function () {
  const LOGO = "../../marca/logo/tikquet-logo-horizontal.svg";
  const SVG_NS = "http://www.w3.org/2000/svg";

  const ICONOS = {
    descubri: [
      ["circle", { cx: "12", cy: "12", r: "9" }],
      ["path", { d: "m15.5 8.5-2 5-5 2 2-5 5-2Z" }],
    ],
    buscar: [
      ["circle", { cx: "11", cy: "11", r: "7" }],
      ["path", { d: "m20 20-3.5-3.5" }],
    ],
    entradas: [
      ["path", { d: "M3 8a2 2 0 0 0 2-2h14a2 2 0 0 0 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 0-2 2H5a2 2 0 0 0-2-2v-2a2 2 0 0 0 0-4V8Z" }],
      ["path", { d: "M14 6v12", "stroke-dasharray": "2 2" }],
    ],
    perfil: [
      ["circle", { cx: "12", cy: "8", r: "4" }],
      ["path", { d: "M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" }],
    ],
    eventos: [
      ["rect", { x: "3", y: "5", width: "18", height: "16", rx: "3" }],
      ["path", { d: "M3 10h18M8 3v4M16 3v4" }],
    ],
    cuentas: [
      ["circle", { cx: "9", cy: "8", r: "3.5" }],
      ["path", { d: "M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5" }],
      ["path", { d: "M16 4.5a3.5 3.5 0 0 1 0 7M18 15c2 .7 3 2.3 3.5 5" }],
    ],
    devoluciones: [
      ["path", { d: "M4 12a8 8 0 1 0 2.5-5.8" }],
      ["path", { d: "M4 4v4h4" }],
    ],
    ingresar: [
      ["path", { d: "M10 17l5-5-5-5" }],
      ["path", { d: "M15 12H3" }],
      ["path", { d: "M14 4h5a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-5" }],
    ],
  };

  function el(tag, attrs = {}, hijos = []) {
    const nodo = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== undefined && v !== null) nodo.setAttribute(k, v);
    }
    for (const h of hijos) {
      nodo.appendChild(typeof h === "string" ? document.createTextNode(h) : h);
    }
    return nodo;
  }

  function crearIcono(nombre) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    for (const [forma, attrs] of ICONOS[nombre] || []) {
      const f = document.createElementNS(SVG_NS, forma);
      for (const [k, v] of Object.entries(attrs)) f.setAttribute(k, v);
      svg.appendChild(f);
    }
    return svg;
  }

  const ROLES = {
    publico: {
      nav: [["cartelera", "Cartelera", "publico-cartelera.html"], ["buscar", "Buscar", "publico-buscar.html"]],
      tabs: [
        ["cartelera", "Descubrí", "publico-cartelera.html", "descubri"],
        ["buscar", "Buscar", "publico-buscar.html", "buscar"],
        ["login", "Ingresar", "publico-login.html", "ingresar"],
      ],
    },
    cliente: {
      persona: ["AP", "Ana Pérez", "Cliente"],
      nav: [
        ["cartelera", "Cartelera", "publico-cartelera.html"],
        ["buscar", "Buscar", "publico-buscar.html"],
        ["compras", "Mis compras", "cliente-compras.html"],
        ["perfil", "Mi perfil", "cliente-perfil.html"],
      ],
      tabs: [
        ["cartelera", "Descubrí", "publico-cartelera.html", "descubri"],
        ["buscar", "Buscar", "publico-buscar.html", "buscar"],
        ["compras", "Mis entradas", "cliente-compras.html", "entradas"],
        ["perfil", "Perfil", "cliente-perfil.html", "perfil"],
      ],
    },
    owner: {
      persona: ["PF", "Producciones Faro", "Event owner"],
      nav: [
        ["cartelera", "Cartelera", "publico-cartelera.html"],
        ["buscar", "Buscar", "publico-buscar.html"],
        ["eventos", "Mis eventos", "owner-mis-eventos.html"],
        ["perfil", "Mi perfil", "cliente-perfil.html"],
      ],
      tabs: [
        ["cartelera", "Descubrí", "publico-cartelera.html", "descubri"],
        ["eventos", "Mis eventos", "owner-mis-eventos.html", "eventos"],
        ["perfil", "Perfil", "cliente-perfil.html", "perfil"],
      ],
    },
    admin: {
      persona: ["AD", "Administración", "Administrador"],
      nav: [
        ["cartelera", "Cartelera", "publico-cartelera.html"],
        ["buscar", "Buscar", "publico-buscar.html"],
        ["eventos", "Mis eventos", "owner-mis-eventos.html"],
        ["cuentas", "Cuentas", "admin-cuentas.html"],
        ["devoluciones", "Devoluciones", "admin-devoluciones.html"],
        ["perfil", "Mi perfil", "cliente-perfil.html"],
      ],
      tabs: [
        ["cartelera", "Descubrí", "publico-cartelera.html", "descubri"],
        ["cuentas", "Cuentas", "admin-cuentas.html", "cuentas"],
        ["devoluciones", "Devoluciones", "admin-devoluciones.html", "devoluciones"],
        ["perfil", "Perfil", "cliente-perfil.html", "perfil"],
      ],
    },
  };

  const b = document.body;
  const rol = ROLES[b.dataset.rol] || ROLES.publico;
  const actual = b.dataset.actual || "";

  const franja = el("div", { class: "mk-barra" }, [
    el("div", { class: "contenedor" }, [
      el("b", {}, ["Mockup"]),
      el("span", {}, [b.dataset.titulo || ""]),
      el("a", { href: "../index.html" }, ["Índice de pantallas"]),
    ]),
  ]);

  const elementosHeader = [];
  elementosHeader.push(franja);

  if (b.dataset.sinBarra === undefined) {
    const nav = el(
      "nav",
      {},
      rol.nav.map(([id, texto, href]) =>
        el("a", { href, class: id === actual ? "actual" : undefined }, [texto]),
      ),
    );
    const usuario = rol.persona
      ? el("div", { class: "usuario" }, [
          el("span", { class: "avatar" }, [rol.persona[0]]),
          el("span", { class: "quien" }, [
            el("b", {}, [rol.persona[1]]),
            el("br"),
            el("span", { class: "rol" }, [rol.persona[2]]),
          ]),
          el("a", { href: "publico-cartelera.html", class: "btn ter chico solo-escritorio" }, ["Salir"]),
        ])
      : el("div", { class: "usuario" }, [
          el("a", { href: "publico-login.html", class: "btn sec chico" }, ["Ingresar"]),
          el("a", { href: "publico-registro.html", class: "btn prim chico solo-escritorio" }, ["Registrarme"]),
        ]);
    const barra = el("header", { class: "app-barra" }, [
      el("div", { class: "contenedor" }, [
        el("a", { href: "publico-cartelera.html" }, [
          el("img", { class: "logo", src: LOGO, alt: "Tik-quet" }),
        ]),
        nav,
        usuario,
      ]),
    ]);
    elementosHeader.push(barra);
  }

  b.prepend(...elementosHeader);

  if (b.dataset.sinTabs === undefined) {
    const tabs = el(
      "nav",
      { class: "app-tabbar", "aria-label": "Navegación principal" },
      rol.tabs.map(([id, texto, href, ic]) =>
        el("a", { href, class: id === actual ? "actual" : undefined }, [crearIcono(ic), texto]),
      ),
    );
    b.appendChild(tabs);
  }
})();
