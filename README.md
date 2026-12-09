# Web Cine: Sistema de reservas de un cine

Proyecto final de Arquitectura del Software (UIE).

Autores: Álvaro Dosil, Xabier Girón, Helena Pérez, Pablo Ferro y Lucía Pardo.

Entrega: 11/12/2026, 14:59.

## Backend con autenticación JWT

API REST con FastAPI, Pydantic 2 y SQLite mediante SQLAlchemy, basada en el ejemplo
`fast-api-uie-main` y en los modelos y reglas de nuestro `CineService`.
El registro `POST /usuarios` crea usuarios normales con contraseña hasheada mediante bcrypt.
El login `POST /token` usa el formulario OAuth2 de la Práctica 4. Los JWT se comprueban
contra la tabla `usuarios` en SQLite. El administrador inicial se crea desde
`backend/.env`; el archivo contiene su hash bcrypt, nunca la contraseña en claro.
Las consultas del catálogo son públicas y la gestión requiere un token de administrador.
La compra como invitado devuelve un token limitado a esa reserva durante 90 días.

Antes de arrancar, copia `backend/.env.example` a `backend/.env`, genera una clave
con `python -c "import secrets; print(secrets.token_hex(32))"` y un hash con:

```powershell
python -c "import bcrypt,getpass; print(bcrypt.hashpw(getpass.getpass('Contraseña: ').encode(),bcrypt.gensalt()).decode())"
```

Rellena `JWT_SECRET`, `ADMIN_EMAIL` y `ADMIN_PASSWORD_HASH`. En el primer arranque
se crea el administrador en SQLite. Si ya existe, cambiar el hash del archivo
no cambia la contraseña guardada en la base de datos.

## Instalación y ejecución en Windows

Necesitas Python 3.12 o superior. Desde la raíz del proyecto, en PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Si utilizas otra versión compatible, sustituye `py -3.12` por el comando de tu
instalación, por ejemplo `python`. No hace falta activar el entorno virtual.
Si el lanzador indica que no hay Python instalado, instala Python antes de empezar.

El entorno virtual existente se conserva en la raíz para no romper sus rutas y no
se sube a Git. Si ya está instalado, ejecuta solo los dos últimos comandos.
Si tenías el servidor abierto antes de mover las carpetas, detenlo con Ctrl+C
y arráncalo de nuevo desde backend/.

Abre **http://127.0.0.1:8000/docs**. En cada operación selecciona **Try it out**,
rellena los campos y pulsa **Execute**. Detén el servidor con `Ctrl+C`.

## Ejecución con Docker

Alternativa a la instalación anterior: no necesitas Python, solo Docker Desktop
abierto. Desde la raíz del proyecto:

```powershell
docker compose up --build
```

La API queda en **http://localhost:8000/docs**. Para pararla, `Ctrl+C` o
`docker compose down`.

- La imagen se construye con `backend/Dockerfile` (Python 3.12 slim). Copia
  primero `requirements.txt` para aprovechar la caché de capas y se ejecuta con
  un usuario sin privilegios.
- La base SQLite se guarda en el volumen `cine-data`, montado en `/app/data`.
  Los datos se conservan aunque se reconstruya o se elimine el contenedor.
- La ruta de la base se pasa con la variable de entorno `DATABASE_URL`, definida
  en `docker-compose.yml`; no hay configuración ni secretos dentro de la imagen.
- Los secretos de la autenticación JWT (`JWT_SECRET`, `JWT_EXPIRE_MINUTES`,
  `ADMIN_EMAIL`, `ADMIN_PASSWORD_HASH`, `ADMIN_NOMBRE`) se leen de `backend/.env`.
  Antes del primer arranque, copia `backend/.env.example` como `backend/.env` y
  rellénalo. Ese fichero no se sube a Git ni entra en la imagen. Es obligatorio.
- `backend/.dockerignore` deja fuera de la imagen el entorno virtual, la caché
  de Python y la base local.

Para borrar también los datos guardados: `docker compose down -v`.

## Simulación de la cartelera

Para preparar la demostración, configura `ADMIN_EMAIL=admin@cine.com` y
`ADMIN_NOMBRE=Administrador del cine` en `backend/.env`. Genera el secreto y el
hash bcrypt como se indica arriba. Escribe el hash entre comillas simples para
que Compose conserve los signos de dólar. Si ya tienes un archivo local, conserva
sus valores y ajusta solo los de la demostración.

Con Docker, arranca la aplicación con un fichero SQLite independiente dentro del
volumen persistente. Desde la raíz en PowerShell:

```powershell
$env:CINE_DB_FILE = 'cine-demo.db'
docker compose up -d --build
py -3.12 scripts/simulacion_cine.py
```

El script necesita únicamente Python estándar y la API en marcha. Pide la
contraseña del administrador y la que se usará para registrar a **Cliente Demo**
(`cliente@example.com`, mínimo ocho caracteres). En siguientes ejecuciones usa
las mismas contraseñas. Para una ejecución desatendida, el proceso puede recibir
`CINE_ADMIN_PASSWORD` y `CINE_CLIENTE_PASSWORD` del entorno local.

Sin Docker, configura `$env:DATABASE_URL = 'sqlite:///data/cine-demo.db'` **antes**
de iniciar Uvicorn desde `backend/`. Arranca el frontend con `serve.py` como se
explica abajo y ejecuta el mismo script desde la raíz en otra terminal. Si usas
otro puerto de API, configura `CINE_API` con su URL.

La simulación consulta el catálogo y programa dos pases por día desde mañana
hasta el séptimo día, a las 16:30 y 20:30, por 7,50 € y 9,50 €. Alterna las tres
salas y crea compras por HTTP hasta alcanzar cinco niveles de ocupación.
La primera compra de cada sesión pertenece al cliente demo. El resto son compras
de invitados. Al repetirla el mismo día se reutilizan las fichas y los pases y se
conservan también las compras manuales. En días sucesivos se añade el nuevo día.

En **Cuenta y gestión**, entra como administrador para editar películas y sesiones
o como cliente para consultar tus entradas en **Mis reservas**. Las compras como
invitado se recuperan en el navegador de compra mediante el token de cada entrada.
Para comprobar la persistencia en Docker, ejecuta `docker compose restart`, espera
a que responda la API y vuelve a lanzar el script. Mantén el volumen y el mismo
valor de `CINE_DB_FILE` al recrear los contenedores.

Los carteles son miniaturas remotas de MoviePosterDB para esta demostración
docente. El archivo permite insertar las previsualizaciones pequeñas y los
derechos de las obras corresponden a sus titulares.
[Condiciones del archivo](https://movieposterdb.com/it/terms) ·
[Documentación de inserción](https://movieposterdb.com/it/embed/docs).
Los botones abren los avances de Warner Bros. y 20th Century Studios en YouTube.
La carga de las imágenes y la reproducción de los avances requieren Internet.

## Frontend

Interfaz web en HTML, CSS y JavaScript nativo (sin dependencias ni paso de compilación) en `frontend/`.

- **Cartelera** con buscador y filtro por género, y próxima sesión destacada.
- **Película**: sesiones futuras agrupadas por día, con butacas libres.
- **Reserva**: mapa de butacas de la sala (accesible con teclado), total en directo y datos del cliente.
  Si otra persona ocupa una butaca mientras eliges, se actualiza el mapa y se avisa.
- **Entrada** con código de reserva, imprimible, y **Mis reservas** para clientes e invitados.
- **Gestión**: alta, edición y borrado de películas y sesiones, y consulta de salas, con los errores de la API (`409`, `422`) mostrados en pantalla.

Con Docker (backend y frontend a la vez): `docker compose up --build` y abre **http://localhost:8080**.

Sin Docker, con el backend ya arrancado en el puerto 8000, desde `frontend/`:

```powershell
py -3.12 serve.py
```

y abre **http://127.0.0.1:8080**. `serve.py` sirve la web y reenvía `/api/` al backend (como nginx en Docker), así que no hace falta configurar CORS. La URL de la API se cambia en `frontend/config.js`.

## Primera prueba manual

1. Ejecuta `GET /salas` y copia el `id` de una sala. Las tres salas fijas se crean
   automáticamente al iniciar por primera vez.
2. Usa **Authorize** en Swagger con el correo y la contraseña del administrador
   configurados antes de ejecutar las rutas de gestión.
3. Ejecuta `POST /peliculas` con este cuerpo y copia el `id` devuelto:

```json
{
  "nombre": "La Bola Negra",
  "duracion": 120,
  "genero": "Comedia"
}
```

4. Ejecuta `POST /sesiones`, sustituyendo los identificadores. Elige una fecha
   futura en la hora local del cine, sin `Z` ni desplazamiento horario:

```json
{
  "pelicula_id": "ID_DE_LA_PELICULA",
  "sala_id": "ID_DE_LA_SALA",
  "fecha": "2027-01-15T18:00:00",
  "precio": 8.50
}
```

5. Copia el `id` de la sesión y ejecuta `POST /reservas`:

```json
{
  "sesion_id": "ID_DE_LA_SESION",
  "butacas": ["A1", "A2"],
  "email": "ana@example.com",
  "nombre": "Ana"
}
```

6. La reserva debe devolver un total de 17. Consulta
   `GET /sesiones/{sesion_id}/butacas` y `GET /reservas?email=ana@example.com`.
7. Si repites la compra de las mismas butacas, debes recibir `409`.
8. Reinicia el servidor: las salas, películas, sesiones, reservas y usuarios deben conservarse.

### Comprobaciones realizadas

Se verificaron las 17 operaciones de la API mediante 49 comprobaciones de
respuestas HTTP, utilizando una base SQLite temporal independiente de los datos
locales. Se comprobaron las operaciones de creación, consulta, modificación y
borrado, las validaciones y los errores esperados.

También se verificó que dos compras simultáneas de la misma butaca producen una
reserva aceptada y otra rechazada, y que los datos y la ocupación se conservan
tras reiniciar el servidor. La comprobación de dependencias con `pip check`
no detectó incompatibilidades.

La prueba de integración de la simulación arranca Uvicorn en un puerto temporal y
crea una base SQLite independiente. Desde la raíz, con las dependencias instaladas:

```powershell
.\.venv\Scripts\python.exe backend/tests/test_simulacion.py
```

Comprueba la migración de una ficha anterior, JWT, permisos, ocupación, compras de
invitado con el mismo correo que una cuenta, reinicio de la API y segunda ejecución.

## Endpoints

| Método | Ruta | Función |
|---|---|---|
| GET | `/` | Información y enlace a documentación |
| GET, POST | `/peliculas` | Listar y crear películas |
| GET, PUT, DELETE | `/peliculas/{pelicula_id}` | Consultar, sustituir datos y eliminar |
| GET | `/salas` | Listar salas fijas |
| GET | `/salas/{sala_id}` | Consultar una sala |
| GET, POST | `/sesiones` | Listar y crear sesiones |
| GET, PUT, DELETE | `/sesiones/{sesion_id}` | Consultar, sustituir datos y eliminar |
| GET | `/sesiones/{sesion_id}/butacas` | Butacas disponibles y ocupadas |
| POST | `/reservas` | Comprar una o varias butacas |
| GET | `/reservas?email=...` | Consultar por correo (solo administración) |
| GET | `/usuarios/me` | Identidad y rol de la cuenta autenticada |
| GET | `/mis-reservas` | Compras realizadas con la cuenta autenticada |
| GET | `/reservas/{reserva_id}` | Consultar una reserva |

`GET /sesiones` admite el filtro opcional `pelicula_id`. Los `PUT` requieren
los mismos campos que los `POST` correspondientes.

Respuestas: `201` al crear, `204` al borrar, `404` si el recurso no existe,
`409` ante conflictos, `422` para datos inválidos y `503` si SQLite no está disponible.

## Reglas de negocio y almacenamiento

- Salas fijas: sala 1 de 8 × 6, sala 2 de 6 × 7 y sala 3 de 10 × 5.
- Compra como invitado; se reutiliza el cliente por email normalizado a minúsculas.
- Las butacas se normalizan a mayúsculas; deben existir, estar libres y no repetirse.
- Una reserva incluye varias butacas. El total se redondea a dos decimales.
- Las sesiones deben ser futuras, con precio positivo de hasta dos decimales,
  y no pueden solaparse en la misma sala.
- No se reservan sesiones que ya han comenzado.
- No se elimina una película con sesiones ni se cambia su duración.
- No se modifica ni elimina una sesión con reservas.
- Las reservas y la ocupación se guardan en una única transacción. SQLite serializa
  las transacciones y una clave compuesta impide repetir una butaca en una sesión.

La base se crea en `backend/data/cine.db` y está excluida de Git. Puedes configurar otra
ruta SQLite con la variable `DATABASE_URL`, por ejemplo `sqlite:///data/prueba.db`.
Las fechas usan la hora local del servidor; configura el equipo con la hora del cine.

Para reutilizar la lógica original, el adaptador carga el catálogo completo en un
`CineService` por transacción. Es una implementación para la primera prueba con pocos
datos; para mayor volumen convendrá consultar únicamente los registros necesarios.
La demostración independiente `python -m cine.main`, desde `backend/`, sigue usando memoria y no modifica
la base de la API.

## Estructura

```text
backend/
  app/                 Aplicación FastAPI, endpoints, esquemas y persistencia
  cine/                Modelos y reglas de negocio del cine
  data/                Base SQLite local (ignorada por Git)
  requirements.txt     Dependencias con versiones fijadas
  Dockerfile           Imagen del backend
  .dockerignore        Archivos excluidos de la imagen
frontend/
  index.html, config.js  Página única y configuración de la URL de la API
  js/                    Enrutador, cliente de la API y pantallas (views/)
  css/styles.css         Estilos
  nginx.conf, Dockerfile Imagen del frontend (nginx)
  serve.py               Servidor local sin Docker
docker-compose.yml     Arranque de backend y frontend
README.md
.gitignore
```

Los endpoints están en `backend/app/main.py`.
