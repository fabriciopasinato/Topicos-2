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

  const ICONOS = {
    descubri: '<path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
    entradas: '<path d="M3 8a2 2 0 0 0 2-2h14a2 2 0 0 0 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 0-2 2H5a2 2 0 0 0-2-2v-2a2 2 0 0 0 0-4V8Z"/><path d="M14 6v12" stroke-dasharray="2 2"/>',
    perfil: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
    eventos: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    cuentas: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 15c2 .7 3 2.3 3.5 5"/>',
    devoluciones: '<path d="M4 12a8 8 0 1 0 2.5-5.8"/><path d="M4 4v4h4"/>',
    ingresar: '<path d="M10 17l5-5-5-5"/><path d="M15 12H3"/><path d="M14 4h5a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-5"/>',
  };
  const icono = (n) =>
    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONOS[n]}</svg>`;

  const ROLES = {
    publico: {
      nav: [["cartelera", "Cartelera", "publico-cartelera.html"]],
      tabs: [["cartelera", "Descubrí", "publico-cartelera.html", "descubri"], ["login", "Ingresar", "publico-login.html", "ingresar"]],
    },
    cliente: {
      persona: ["AP", "Ana Pérez", "Cliente"],
      nav: [["cartelera", "Cartelera", "publico-cartelera.html"], ["compras", "Mis compras", "cliente-compras.html"], ["perfil", "Mi perfil", "cliente-perfil.html"]],
      tabs: [["cartelera", "Descubrí", "publico-cartelera.html", "descubri"], ["compras", "Mis entradas", "cliente-compras.html", "entradas"], ["perfil", "Perfil", "cliente-perfil.html", "perfil"]],
    },
    owner: {
      persona: ["PF", "Producciones Faro", "Event owner"],
      nav: [["cartelera", "Cartelera", "publico-cartelera.html"], ["eventos", "Mis eventos", "owner-mis-eventos.html"], ["perfil", "Mi perfil", "cliente-perfil.html"]],
      tabs: [["cartelera", "Descubrí", "publico-cartelera.html", "descubri"], ["eventos", "Mis eventos", "owner-mis-eventos.html", "eventos"], ["perfil", "Perfil", "cliente-perfil.html", "perfil"]],
    },
    admin: {
      persona: ["AD", "Administración", "Administrador"],
      nav: [["cartelera", "Cartelera", "publico-cartelera.html"], ["eventos", "Mis eventos", "owner-mis-eventos.html"], ["cuentas", "Cuentas", "admin-cuentas.html"], ["devoluciones", "Devoluciones", "admin-devoluciones.html"], ["perfil", "Mi perfil", "cliente-perfil.html"]],
      tabs: [["cartelera", "Descubrí", "publico-cartelera.html", "descubri"], ["cuentas", "Cuentas", "admin-cuentas.html", "cuentas"], ["devoluciones", "Devoluciones", "admin-devoluciones.html", "devoluciones"], ["perfil", "Perfil", "cliente-perfil.html", "perfil"]],
    },
  };

  const b = document.body;
  const rol = ROLES[b.dataset.rol] || ROLES.publico;
  const actual = b.dataset.actual || "";

  const franja = `<div class="mk-barra"><div class="contenedor"><b>Mockup</b><span>${b.dataset.titulo || ""}</span><a href="../index.html">Índice de pantallas</a></div></div>`;

  const nav = rol.nav.map(([id, texto, href]) => `<a href="${href}" class="${id === actual ? "actual" : ""}">${texto}</a>`).join("");
  const usuario = rol.persona
    ? `<div class="usuario"><span class="avatar">${rol.persona[0]}</span><span class="quien"><b>${rol.persona[1]}</b><br><span class="rol">${rol.persona[2]}</span></span><a href="publico-cartelera.html" class="btn ter chico solo-escritorio">Salir</a></div>`
    : `<div class="usuario"><a href="publico-login.html" class="btn sec chico">Ingresar</a><a href="publico-registro.html" class="btn prim chico solo-escritorio">Registrarme</a></div>`;
  const barra = b.dataset.sinBarra === undefined
    ? `<header class="app-barra"><div class="contenedor"><a href="publico-cartelera.html"><img class="logo" src="${LOGO}" alt="Tik-quet"></a><nav>${nav}</nav>${usuario}</div></header>`
    : "";

  const tabs = b.dataset.sinTabs === undefined
    ? `<nav class="app-tabbar" aria-label="Navegación principal">${rol.tabs.map(([id, texto, href, ic]) => `<a href="${href}" class="${id === actual ? "actual" : ""}">${icono(ic)}${texto}</a>`).join("")}</nav>`
    : "";

  b.insertAdjacentHTML("afterbegin", franja + barra);
  b.insertAdjacentHTML("beforeend", tabs);
})();
