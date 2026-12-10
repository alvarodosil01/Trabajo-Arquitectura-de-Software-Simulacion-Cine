# Web Cine: Sistema de reservas de un cine

Proyecto final de Arquitectura del Software (UIE).

Autores: Álvaro Dosil, Xabier Girón, Helena Pérez, Pablo Ferro y Lucía Pardo.

Entrega: 11/12/2026, 14:59.

## En pocas palabras

Web Cine es la web de venta de entradas de un cine pequeño con tres salas. Resuelve
el problema más grave de una taquilla online: **que dos personas compren la misma
butaca a la vez**. Cualquiera puede comprar sin registrarse; quien quiera puede
crearse una cuenta para tener sus compras juntas, y el administrador gestiona la
cartelera y las sesiones desde un panel protegido con JWT.

| Requisito de la entrega final | Dónde está |
|---|---|
| Clases y métodos del problema (Práctica 1) | `backend/cine/models` y `backend/cine/services/cine_service.py` |
| API REST orientada a servicios (Práctica 2) | `backend/app/main.py` (23 operaciones, documentadas en `/docs`) |
| Seguridad con tokens JWT (Práctica 4) | `backend/app/security.py` (bcrypt, HS256, roles) |
| Contenerización con Docker (Práctica 3) | `backend/Dockerfile`, `frontend/Dockerfile` y `docker-compose.yml` |
| Dependencias | `backend/requirements.txt` |
| Requisitos y diagramas | `docs/requisitos/` y `docs/modelado/` |
| Presentación | `docs/presentacion/` |

## Arquitectura

Cliente-servidor en capas, desplegado en dos contenedores:

```mermaid
flowchart LR
    nav["Navegador"] -->|":8080"| fe["frontend<br/>nginx + HTML/CSS/JS"]
    fe -->|"/api/ → :8000"| api["app (FastAPI)<br/>validación y JWT"]
    sim["scripts/simulacion_cine.py"] -->|":8000"| api
    api --> dom["cine (dominio)<br/>CineService y reglas"]
    api --> db[("SQLite<br/>volumen cine-data")]
```

- **`backend/cine`** contiene las clases del dominio (`Pelicula`, `Sala`, `Sesion`,
  `Cliente`, `Reserva`) y `CineService`, con todas las reglas del cine. No sabe nada
  de HTTP ni de la base de datos.
- **`backend/app`** es la API: valida los datos con Pydantic, comprueba los tokens,
  carga el servicio desde SQLite en una transacción (`BEGIN IMMEDIATE`) y guarda el
  resultado. `crud.py` es el adaptador entre el dominio y las tablas.
- **`frontend`** es una web sin dependencias que solo habla con la API.

## Documentación

- `docs/modelado/modelado.md`: 15 diagramas en Mermaid (contexto, casos de uso,
  tres de secuencia, dos de clases, dos de actividad, tres de estado, flujo de datos,
  componentes y despliegue), actualizados con la versión final del código.
  `docs/modelado/Modelado_Web_Cine.pdf` es la misma documentación en PDF.
- `docs/requisitos/Requisitos_Web_Cine.docx`: documento de requisitos, versión 2.
  El apartado 1.4 resume qué ha cambiado respecto a la primera entrega.
- `docs/presentacion/`: presentación de la sesión final (5 minutos) y guion del equipo.

## Backend con autenticación JWT

API REST con FastAPI, Pydantic 2 y SQLite mediante SQLAlchemy, basada en el ejemplo
`fast-api-uie-main` y en los modelos y reglas de nuestro `CineService`.
El registro `POST /usuarios` crea usuarios normales con contraseña hasheada mediante bcrypt.
El login `POST /token` usa el formulario OAuth2 de la Práctica 4. Los JWT se comprueban
contra la tabla `usuarios` en SQLite. El administrador inicial se crea desde
`backend/.env`; el archivo contiene su hash bcrypt, nunca la contraseña en claro.
Las consultas del catálogo son públicas y la gestión requiere un token de administrador.
Las funciones `get_password_hash()` y `verify_password()` de `app/security.py`
centralizan el hashing y la verificación de contraseñas, siguiendo la Práctica 4.
Los JWT de cuenta utilizan HS256 y caducan por defecto a los 30 minutos.
Las compras autenticadas quedan vinculadas a la cuenta; las compras como invitado
se recuperan mediante un token limitado a esa reserva durante 90 días.

Antes de arrancar, copia `backend/.env.example` a `backend/.env`. Con Python y bcrypt
instalados (consulta el primer bloque de instalación de Windows), genera una clave
con `python -c "import secrets; print(secrets.token_hex(32))"` y un hash con:

```powershell
python -c "import bcrypt,getpass; print(bcrypt.hashpw(getpass.getpass('Contraseña: ').encode(),bcrypt.gensalt()).decode())"
```

Rellena `JWT_SECRET` (mínimo 32 caracteres), `ADMIN_EMAIL` y `ADMIN_PASSWORD_HASH`.
Escribe el hash entre comillas simples para conservar los signos `$`. Si utilizas
el entorno virtual sin activarlo, sustituye `python` por `.\.venv\Scripts\python.exe`.
En el primer arranque
se crea el administrador en SQLite. Si ya existe, cambiar el hash del archivo
no cambia la contraseña guardada en la base de datos.

## Instalación y ejecución en Windows

Necesitas Python 3.12 o superior. Desde la raíz del proyecto, en PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

Configura `backend/.env` como se indica arriba antes de iniciar el servidor:

```powershell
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

Alternativa a la instalación anterior: Docker Desktop ejecuta ambos servicios sin
necesidad de instalar sus dependencias en el equipo. Para generar el hash inicial
y ejecutar la simulación desde el equipo, necesitas Python (y bcrypt para el hash).
Configura primero `backend/.env`. Desde la raíz del proyecto:

```powershell
docker compose up --build
```

La API queda en **http://localhost:8000/docs** y la web en
**http://localhost:8080**. Para pararlas, `Ctrl+C` o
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

Para borrar también los datos guardados: `docker compose down -v`
(esta orden elimina el volumen y sus bases de datos; úsala solo si quieres perder esos datos).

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
```

Espera a que la API responda en http://localhost:8000/ y ejecuta:

```powershell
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

La simulación consulta el catálogo de cinco películas (Interstellar, Dune: Parte dos,
Avatar, El Señor de los Anillos: La Comunidad del Anillo y Titanic) y programa dos
pases por día desde mañana hasta el séptimo día: 14 sesiones a las 16:30 y 20:30,
por 7,50 € y 9,50 €. Alterna las tres salas y crea compras por HTTP hasta alcanzar
cinco niveles de ocupación (20 %, 50 %, 80 %, 93 % y 100 %, según el aforo).
En sesiones inicialmente vacías, la primera compra pertenece al cliente demo.
El resto son compras de invitados. Al repetirla el mismo día se reutilizan las fichas y los pases y se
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
- **Película**: cartel, sinopsis, enlace al tráiler de YouTube y sesiones futuras agrupadas por día, con butacas libres.
- **Reserva**: mapa de butacas de la sala (accesible con teclado), total en directo y datos del cliente.
  Si otra persona ocupa una butaca mientras eliges, se actualiza el mapa y se avisa.
- **Entrada** con código de reserva, imprimible, y **Mis reservas** para clientes e invitados.
- **Cuenta y gestión**: inicio y cierre de sesión; el administrador ve indicadores de ocupación y puede dar de alta, editar y borrar películas y sesiones, y consultar salas. Los errores de la API se muestran en pantalla.
  La web no tiene formulario de registro: las cuentas se crean con `POST /usuarios` desde `/docs` (o con el script de simulación).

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

5. Copia el `id` de la sesión. En **Authorize**, cierra la autorización del administrador
   para realizar la compra como invitado; después ejecuta `POST /reservas`:

```json
{
  "sesion_id": "ID_DE_LA_SESION",
  "butacas": ["A1", "A2"],
  "email": "ana@example.com",
  "nombre": "Ana"
}
```

6. La reserva debe devolver un total de 17 € y un `access_token`. Copia el `id` y el
   token de reserva. Consulta `GET /sesiones/{sesion_id}/butacas` para verificar la ocupación.
7. Sin autorización, repite la compra de las mismas butacas: debes recibir `409`.
   Autoriza de nuevo al administrador para consultar `GET /reservas?email=ana@example.com`
   o utiliza el token de reserva en la cabecera `Authorization: Bearer <token>` al consultar
   `GET /reservas/{reserva_id}`.
8. Registra una cuenta normal con `POST /usuarios`, inicia sesión mediante `/token` y
   compra otras butacas utilizando el correo de esa cuenta. Comprueba que `/mis-reservas`
   devuelve sus compras autenticadas y que las operaciones administrativas devuelven `403`.
9. Reinicia el servidor: las salas, películas, sesiones, reservas y usuarios deben conservarse.

### Comprobaciones realizadas

En la versión anterior a la integración de JWT se verificaron las 17 operaciones
de la API mediante 49 comprobaciones de respuestas HTTP, utilizando una base SQLite
temporal independiente de los datos locales. La API actual contiene 23 operaciones. Se comprobaron las operaciones de creación, consulta, modificación y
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
Esta prueba se ha ejecutado sobre la versión final del repositorio (commit `e157b3c`)
y termina en `OK`. También se comprobó a mano que, si dos compras de la misma butaca
llegan a la vez, la API acepta una (`201`) y rechaza la otra (`409 La butaca … está ocupada`).

## Endpoints

| Método | Ruta | Función | Permisos |
|---|---|---|---|
| GET | `/` | Información y enlace a documentación | Público |
| POST | `/token` | Autenticación OAuth2 y obtención de JWT | Público |
| POST | `/usuarios` | Registrar una cuenta normal | Público |
| GET | `/usuarios` | Listar usuarios (sin contraseñas ni hashes) | Administrador |
| GET | `/usuarios/me` | Identidad y rol de la cuenta autenticada | Cuenta autenticada |
| GET | `/admin/me` | Identidad del administrador | Administrador |
| GET | `/peliculas` | Listar películas | Público |
| POST | `/peliculas` | Crear película | Administrador |
| GET | `/peliculas/{pelicula_id}` | Consultar película | Público |
| PUT, DELETE | `/peliculas/{pelicula_id}` | Actualizar o eliminar película | Administrador |
| GET | `/salas` | Listar salas fijas | Público |
| GET | `/salas/{sala_id}` | Consultar una sala | Público |
| GET | `/sesiones` | Listar sesiones | Público |
| POST | `/sesiones` | Crear sesión | Administrador |
| GET | `/sesiones/{sesion_id}` | Consultar sesión | Público |
| PUT, DELETE | `/sesiones/{sesion_id}` | Actualizar o eliminar sesión | Administrador |
| GET | `/sesiones/{sesion_id}/butacas` | Butacas disponibles y ocupadas | Público |
| POST | `/reservas` | Comprar una o varias butacas | Invitado o cuenta autenticada con su propio email |
| GET | `/reservas?email=...` | Consultar por correo | Administrador |
| GET | `/mis-reservas` | Compras realizadas con la cuenta autenticada | Cuenta autenticada |
| GET | `/reservas/{reserva_id}` | Consultar una reserva | Administrador, cuenta propietaria o token de esa reserva |

`GET /sesiones` admite el filtro opcional `pelicula_id`. Los `PUT` requieren
los campos obligatorios de los `POST` correspondientes. Al actualizar películas,
los campos opcionales `sinopsis`, `poster_url` y `trailer_url` se conservan si se
omiten; se pueden eliminar enviando `null` explícitamente.

Respuestas: `200` al consultar o actualizar, `201` al crear, `204` al borrar,
`401` si falta autenticación válida, `403` si no hay permisos, `404` si el recurso
no existe, `409` ante conflictos, `422` para datos inválidos y `503` si SQLite no
está disponible.

## Reglas de negocio y almacenamiento

- Salas fijas: sala 1 de 8 × 6, sala 2 de 6 × 7 y sala 3 de 10 × 5.
- Compra como invitado o con cuenta autenticada; se reutiliza el cliente por email
  normalizado a minúsculas. Las compras de una cuenta se vinculan a su identidad
  mediante `cuenta_email`; compartir el correo de una compra como invitado no
  concede acceso a ella.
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
  tests/               Prueba de integración de la simulación
  .env.example         Plantilla de configuración de autenticación
  requirements.txt     Dependencias de Python
  Dockerfile           Imagen del backend
  .dockerignore        Archivos excluidos de la imagen
frontend/
  index.html, config.js  Página única y configuración de la URL de la API
  js/                    Enrutador, cliente de la API y pantallas (views/)
  css/styles.css         Estilos
  nginx.conf, Dockerfile Imagen del frontend (nginx)
  serve.py               Servidor local sin Docker
scripts/
  simulacion_cine.py   Cartelera y compras de demostración por HTTP
docs/
  modelado/            Diagramas (modelado.md) y su versión PDF
  requisitos/          Documento de requisitos (versión 2)
  presentacion/        Presentación final y guion
docker-compose.yml     Arranque de backend y frontend
README.md
.gitignore
```

Los endpoints están en `backend/app/main.py`.
