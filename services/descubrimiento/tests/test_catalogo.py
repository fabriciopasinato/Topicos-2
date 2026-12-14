"""Catalogo: localidades y participantes leidos del indice."""


def test_participantes_por_clave_normalizada(catalogo):
    con = catalogo.con_participantes(["Los Piojos", "Ciro y los Persas", "", "  "])
    assert con.participantes == {"los piojos": "Los Piojos", "ciro y los persas": "Ciro y los Persas"}


def test_cada_lectura_conserva_el_resto_del_catalogo(catalogo):
    con = catalogo.con_participantes(["Los Piojos"]).con_localidades(["Quilmes"])
    assert con.participantes == {"los piojos": "Los Piojos"}
    assert con.localidades == {"quilmes": "Quilmes"}
    assert (con.tipos, con.generos) == (catalogo.tipos, catalogo.generos)
    assert con.con_participantes(["La Renga"]).localidades == {"quilmes": "Quilmes"}


def test_la_huella_no_cambia_con_los_participantes(catalogo):
    assert catalogo.con_participantes(["Los Piojos"]).huella() == catalogo.huella()
    assert catalogo.con_localidades(["Quilmes"]).huella() != catalogo.huella()
