"""Cartelera y compras de demostración a través de la API REST."""
import getpass
import json
import os
import random
from datetime import date, datetime, time, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ADMIN = "admin@cine.com"
CLIENTE = "cliente@example.com"
PELICULAS = (
    ("Interstellar", 169, "Ciencia ficción", "Cooper y su tripulación cruzan un agujero de gusano en busca de un planeta habitable.", "14_09/2014/816692/s_816692_593eaeff.jpg", "iZfVDV4WANg"),
    ("Dune: Parte dos", 166, "Ciencia ficción", "Paul Atreides se une a los fremen de Arrakis y afronta el coste de su venganza.", "24_02/2024/15239678/s_dune-part-two-movie-poster_18c5c05f.jpg", "Qv7I3wDfFzI"),
    ("Avatar", 162, "Ciencia ficción y aventura", "En Pandora, Jake Sully conoce al pueblo na’vi y debe decidir a quién debe su lealtad.", "10_08/2009/499549/s_499549_43475538.jpg", "AZS_d_hS2dM"),
    ("El Señor de los Anillos: La Comunidad del Anillo", 178, "Fantasía y aventura", "Frodo abandona la Comarca con un anillo que debe destruir antes de que Sauron lo recupere.", "26_02/2001/120737/s_the-lord-of-the-rings-the-fellowship-of-the-ring-movie-poster_ea7b7867.jpg", "UFNK8qznrPc"),
    ("Titanic", 194, "Romance y drama", "En la travesía inaugural del Titanic, Rose y Jack se conocen poco antes de la colisión con un iceberg.", "12_06/1997/120338/s_120338_80e415d1.jpg", "1EMkCJWQIDY"),
)


def api(ruta, datos=None, token=None, *, formulario=False):
    base = os.getenv("CINE_API", "http://127.0.0.1:8000").rstrip("/")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    cuerpo = None
    if datos is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded" if formulario else "application/json"
        cuerpo = (urlencode(datos) if formulario else json.dumps(datos)).encode()
    with urlopen(Request(base + ruta, cuerpo, headers), timeout=60) as respuesta:
        return json.load(respuesta)


def login(email, password):
    return api("/token", {"username": email, "password": password}, formulario=True)["access_token"]


def poblar(sesion, sala, objetivo, cliente):
    ruta = f"/sesiones/{sesion['id']}/butacas"
    estado = api(ruta)
    libres = set(estado["disponibles"])
    ocupadas = len(estado["ocupadas"])
    compras = 0
    azar = random.Random(sesion["fecha"])
    while ocupadas < objetivo:
        tam = min(azar.choice((1, 2, 2, 3, 4)), objetivo - ocupadas)
        grupos = []
        while not grupos:
            for fila in range(sala["filas"]):
                for inicio in range(1, sala["columnas"] - tam + 2):
                    grupo = [f"{chr(65 + fila)}{n}" for n in range(inicio, inicio + tam)]
                    if libres.issuperset(grupo):
                        grupos.append(grupo)
            if not grupos:
                tam -= 1
        grupo = azar.choice(grupos)
        demo = ocupadas == 0
        nombre = "Cliente Demo" if demo else azar.choice(("Ana", "Luis", "Carmen", "Pablo", "Lucía", "Diego"))
        email = CLIENTE if demo else f"cine-demo-{sesion['id']}-{grupo[0]}@example.com"
        reserva = api("/reservas", {"sesion_id": sesion["id"], "butacas": grupo,
                                    "nombre": nombre, "email": email}, cliente if demo else None)
        if reserva["precio_total"] != round(tam * sesion["precio"], 2):
            raise RuntimeError("Total de la reserva incorrecto")
        libres.difference_update(grupo)
        ocupadas += tam
        compras += 1
    final = api(ruta)
    if not set(final["disponibles"]).issubset(libres):
        raise RuntimeError("La disponibilidad no refleja las compras")
    return compras, len(final["ocupadas"])


def simular():
    api("/")
    admin = login(ADMIN, os.getenv("CINE_ADMIN_PASSWORD") or getpass.getpass("Contraseña del administrador: "))
    api("/admin/me", token=admin)
    password = os.getenv("CINE_CLIENTE_PASSWORD") or getpass.getpass("Contraseña del cliente demo (mínimo 8 caracteres): ")
    try:
        api("/usuarios", {"nombre": "Cliente Demo", "email": CLIENTE, "password": password})
    except HTTPError as exc:
        if exc.code != 409:
            raise
    cliente = login(CLIENTE, password)
    try:
        api("/usuarios", token=cliente)
    except HTTPError as exc:
        if exc.code != 403:
            raise
    else:
        raise RuntimeError("El cliente tiene acceso administrativo")

    catalogo = api("/peliculas")
    peliculas = []
    for nombre, duracion, genero, sinopsis, cartel, video in PELICULAS:
        ficha = dict(nombre=nombre, duracion=duracion, genero=genero, sinopsis=sinopsis,
                     poster_url="https://posters.movieposterdb.com/" + cartel,
                     trailer_url="https://www.youtube.com/watch?v=" + video)
        coincidencias = [p for p in catalogo if p["nombre"].casefold() == nombre.casefold()]
        if coincidencias and (len(coincidencias) != 1 or any(coincidencias[0][k] != v for k, v in ficha.items())):
            raise RuntimeError(f"Ya existe otra ficha de {nombre}. Utiliza la base de demostración.")
        peliculas.append(coincidencias[0] if coincidencias else api("/peliculas", ficha, admin))

    salas = sorted(api("/salas"), key=lambda s: s["numero"])
    sesiones = {(s["sala_id"], s["fecha"]): s for s in api("/sesiones")}
    manana = date.today() + timedelta(days=1)
    nuevas = compras = 0
    for dia in range(7):
        fecha = manana + timedelta(days=dia)
        for turno, hora in enumerate((16, 20)):
            indice = fecha.toordinal() * 2 + turno
            peli = peliculas[indice % 5]
            sala = salas[fecha.toordinal() % len(salas)]
            aforo = sala["filas"] * sala["columnas"]
            inicio = datetime.combine(fecha, time(hora, 30)).isoformat()
            datos = dict(pelicula_id=peli["id"], sala_id=sala["id"], fecha=inicio, precio=7.5 if turno == 0 else 9.5)
            sesion = sesiones.get((sala["id"], inicio))
            if sesion is None:
                sesion = api("/sesiones", datos, admin)
                nuevas += 1
            elif any(sesion[k] != v for k, v in datos.items()):
                raise RuntimeError(f"La sala {sala['numero']} ya tiene otra sesión a las {inicio}")
            objetivo = round(aforo * (0.2, 0.5, 0.8, 0.93, 1)[(fecha.toordinal() + turno * 2) % 5])
            cantidad, vendidas = poblar(sesion, sala, objetivo, cliente)
            compras += cantidad
            print(f"{inicio}  Sala {sala['numero']}  {peli['nombre']}  {vendidas}/{aforo}"
                  + ("  AGOTADA" if vendidas == aforo else ""))
    print(f"5 películas, 14 sesiones ({nuevas} nuevas), {compras} reservas nuevas. Acceso administrativo del cliente rechazado.")


if __name__ == "__main__":
    try:
        simular()
    except HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}: {exc.read().decode()}") from None
    except (URLError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from None
