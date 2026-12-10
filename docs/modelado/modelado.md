## 1. Diagrama de contexto

Delimita el sistema y su entorno. El navegador del usuario carga los carteles
directamente desde MoviePosterDB y abre los tráileres en YouTube; el sistema solo
guarda sus URL. El script de simulación es un cliente externo que usa la misma API REST.

```mermaid
flowchart LR
    invitado["👤 Cliente invitado"]
    usuario["👤 Usuario registrado"]
    admin["👤 Administrador"]
    script["⚙️ Script de simulación<br/>(scripts/simulacion_cine.py)"]

    subgraph sistema["Sistema Web Cine"]
        web["Interfaz web<br/>(frontend)"]
        api["API REST<br/>(backend FastAPI)"]
        web --> api
    end

    db[("Base de datos SQLite<br/>(volumen cine-data)")]
    env["Configuración<br/>backend/.env (secretos JWT, admin)"]
    posters["🌐 MoviePosterDB<br/>(carteles)"]
    yt["🌐 YouTube<br/>(tráileres)"]

    invitado -- "consulta cartelera, compra entradas" --> web
    usuario -- "inicia sesión, compra, consulta sus reservas" --> web
    admin -- "gestiona películas y sesiones" --> web
    admin -. "Swagger /docs" .-> api
    script -- "HTTP: login, sesiones, compras" --> api
    api -- "lee / escribe" --> db
    env -- "se lee al arrancar" --> api
    web -. "carga imágenes" .-> posters
    web -. "enlaza vídeos" .-> yt
```

---

## 2. Diagrama de casos de uso

Tres actores. El **usuario registrado** es una especialización del **cliente invitado**
(puede hacer todo lo que hace el invitado y además consultar sus reservas). Las
operaciones del **administrador** incluyen siempre *Iniciar sesión*, porque requieren
un token JWT con rol `admin`. *Reservar butacas* incluye *Ver butacas disponibles* y,
si otra persona ocupa una butaca a la vez, se extiende con *Actualizar mapa de butacas*.

```mermaid
flowchart LR
    invitado["👤 Cliente invitado"]
    usuario["👤 Usuario registrado"]
    admin["👤 Administrador"]

    usuario -- "generalización" --> invitado

    subgraph sistema["Sistema Web Cine"]
        direction TB
        uc1(["Consultar cartelera<br/>(buscar y filtrar por género)"])
        uc2(["Consultar película y sus sesiones"])
        uc3(["Ver butacas disponibles"])
        uc4(["Reservar butacas"])
        uc4b(["Actualizar mapa de butacas"])
        uc5(["Consultar entrada<br/>(token de reserva)"])
        uc6(["Registrarse"])
        uc7(["Iniciar sesión (JWT)"])
        uc8(["Consultar mis reservas"])
        uc9(["Gestionar películas<br/>(alta, edición, baja)"])
        uc10(["Gestionar sesiones<br/>(programar, editar, borrar)"])
        uc11(["Consultar salas"])
        uc12(["Consultar reservas por email"])
        uc13(["Listar usuarios"])
    end

    invitado --- uc1
    invitado --- uc2
    invitado --- uc3
    invitado --- uc4
    invitado --- uc5
    invitado --- uc6

    usuario --- uc7
    usuario --- uc8

    admin --- uc7
    admin --- uc9
    admin --- uc10
    admin --- uc11
    admin --- uc12
    admin --- uc13

    uc4 -. "«include»" .-> uc3
    uc4b -. "«extend»<br/>[butaca ocupada: 409]" .-> uc4
    uc8 -. "«include»" .-> uc7
    uc9 -. "«include»" .-> uc7
    uc10 -. "«include»" .-> uc7
    uc12 -. "«include»" .-> uc7
    uc13 -. "«include»" .-> uc7
```

---

## 3. Diagramas de secuencia

Siguen el recorrido real de una petición: el navegador llama a la API (FastAPI) a
través de nginx (`/api/`), la dependencia `get_cine_service` abre una transacción
SQLite (`BEGIN IMMEDIATE`) y carga el `CineService`, el servicio aplica las reglas y,
si no hay error, `save_service` guarda los cambios y se confirma la transacción.
Los recuadros `alt` muestran los caminos alternativos y el tiempo avanza de arriba abajo.

### 3.1 Reservar butacas (caso de uso principal)

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente
    participant W as Frontend (sesion.js)
    participant API as API FastAPI
    participant SEC as security
    participant DB as get_cine_service / SQLite
    participant S as cine: CineService
    participant SA as sala: Sala
    participant SE as sesion: Sesion
    participant R as reserva: Reserva

    C->>W: elige butacas, nombre y email y pulsa «Reservar»
    W->>W: comprobar que hay butacas, nombre y email válido
    W->>API: POST /reservas {sesion_id, butacas, email, nombre} [+ Bearer opcional]
    API->>API: validar ReservaInput (Pydantic)
    alt datos no válidos
        API-->>W: 422 Unprocessable Entity
    else datos válidos
        API->>SEC: get_optional_user(token)
        alt token enviado pero no válido o caducado
            SEC-->>API: HTTPException 401
            API-->>W: 401 Unauthorized
        else sin token (invitado) o token válido
            SEC-->>API: None o payload {sub, role}
            API->>DB: BEGIN IMMEDIATE
            DB->>S: load_service(db)
            alt cuenta autenticada con otro email
                API-->>W: 403 Forbidden
            else compra permitida
                API->>S: crear_reserva(sesion_id, butacas, email, nombre)
                alt la sesión no existe
                    S-->>API: NotFoundError
                    API-->>W: 404 Not Found
                else la sesión ya ha comenzado
                    S-->>API: ConflictError
                    API-->>W: 409 Conflict
                else sesión válida
                    S->>S: normalizar email y butacas, rechazar vacías o duplicadas
                    S->>SA: butacas()
                    SA-->>S: lista de butacas de la sala
                    loop para cada butaca b
                        S->>SE: butaca_libre(b)
                        SE-->>S: True / False
                    end
                    alt alguna butaca no existe
                        S-->>API: ValueError
                        API-->>W: 422 Unprocessable Entity
                    else alguna butaca está ocupada
                        S-->>API: ConflictError
                        API-->>W: 409 Conflict
                        W->>API: GET /sesiones/{id}/butacas
                        API-->>W: disponibles y ocupadas
                        W-->>C: mapa actualizado y aviso de butacas perdidas
                    else todas existen y están libres
                        S->>S: reutilizar o crear Cliente por email
                        S->>R: Reserva(cliente_id, sesion_id, total, butacas)
                        S->>SE: ocupar_butacas(butacas)
                        S-->>API: reserva
                        API->>API: reserva.cuenta_email = sub o None
                        API->>DB: save_service(db, cine) y COMMIT
                        API->>SEC: create_access_token(reserva.id, "reserva", 90 días)
                        SEC-->>API: token de reserva
                        API-->>W: 201 Created + ReservaCreadaOutput
                        W->>W: guardar token de la reserva
                        W-->>C: «¡Reserva confirmada!» y entrada (#/reserva/id)
                    end
                end
            end
        end
    end
```

### 3.2 Iniciar sesión (apoyo de los casos de uso del administrador y del usuario)

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuario / Administrador
    participant W as Frontend (gestion.js)
    participant API as API FastAPI
    participant DB as SQLite (tabla usuarios)
    participant SEC as security

    U->>W: email y contraseña
    W->>API: POST /token (formulario OAuth2: username, password)
    API->>API: normalizar email a minúsculas
    API->>DB: get(UsuarioDB, email)
    DB-->>API: usuario o None
    alt el usuario existe
        API->>SEC: verify_password(password, hashed_password)
        SEC-->>API: True / False (bcrypt)
    end
    alt usuario inexistente o contraseña incorrecta
        API-->>W: 401 Email o contraseña incorrectos
        W-->>U: mensaje de error
    else credenciales correctas
        API->>SEC: create_access_token(email, role, 30 min)
        SEC-->>API: JWT HS256 {sub, role, iat, exp, iss}
        API-->>W: 200 OK {access_token, token_type: bearer}
        W->>W: guardar token en sessionStorage
        W-->>U: panel de cuenta o de gestión
    end
```

### 3.3 Programar sesión (administrador)

```mermaid
sequenceDiagram
    autonumber
    actor A as Administrador
    participant API as API FastAPI
    participant SEC as security
    participant DB as get_cine_service / SQLite
    participant S as cine: CineService
    participant SE as nueva: Sesion

    A->>API: POST /sesiones {pelicula_id, sala_id, fecha, precio} + Bearer token
    API->>SEC: get_current_admin → get_current_user(token)
    SEC->>SEC: jwt.decode (firma, exp, iss)
    SEC->>DB: get(UsuarioDB, sub): ¿existe y tiene ese rol?
    alt token ausente, no válido o caducado
        SEC-->>API: 401
        API-->>A: 401 Unauthorized
    else el rol no es admin
        SEC-->>API: 403
        API-->>A: 403 Forbidden
    else administrador autenticado
        API->>API: validar SesionInput (hora local, precio > 0, máx. 2 decimales)
        API->>DB: BEGIN IMMEDIATE
        DB->>S: load_service(db)
        API->>S: crear_sesion(pelicula_id, sala_id, fecha, precio)
        alt película o sala inexistente
            S-->>API: NotFoundError
            API-->>A: 404 Not Found
        else fecha pasada o precio no válido
            S-->>API: ValueError
            API-->>A: 422 Unprocessable Entity
        else datos correctos
            loop para cada sesión existente en la misma sala
                S->>S: ¿se solapa [fecha, fecha + duración)?
            end
            alt se solapa con otra sesión
                S-->>API: ConflictError
                API-->>A: 409 Conflict
            else horario libre
                S->>SE: Sesion(pelicula_id, sala_id, fecha, precio)
                SE-->>S: nueva
                S-->>API: nueva
                API->>DB: save_service(db, cine) y COMMIT
                API-->>A: 201 Created + SesionOutput
            end
        end
    end
```

---

## 4. Diagramas de clases

### 4.1 Dominio del cine (`backend/cine`)

- **Atributos y métodos**: cada clase muestra sus atributos con tipo y sus operaciones.
- **Agregación** (rombo vacío): `CineService` agrupa las colecciones de películas,
  salas, sesiones, clientes y reservas. Las partes tienen vida propia (se guardan en
  SQLite) y el servicio solo las reúne para aplicar las reglas.
- **Generalización** (flecha hacia la clase general): `NotFoundError` y
  `ConflictError` heredan de `ValueError`; la API los traduce a 404, 409 y 422.
- **Asociaciones con multiplicidad**: una película se proyecta en `0..*` sesiones,
  una sala alberga `0..*` sesiones, una sesión tiene `0..*` reservas y un cliente
  realiza `1..*` reservas (solo se crea al comprar). En el código se guardan como
  identificadores (`*_id`).

```mermaid
classDiagram
    direction TB

    class CineService {
        +clientes: dict~str, Cliente~
        +peliculas: dict~str, Pelicula~
        +salas: dict~str, Sala~
        +sesiones: dict~str, Sesion~
        +reservas: dict~str, Reserva~
        -_cargar_salas() None
        +agregar_pelicula(peli: Pelicula) Pelicula
        +actualizar_pelicula(pelicula_id, nombre, duracion, genero, **ficha) Pelicula
        +eliminar_pelicula(pelicula_id) None
        +crear_sesion(pelicula_id, sala_id, fecha, precio) Sesion
        +listar_sesiones(pelicula_id) list~Sesion~
        +actualizar_sesion(sesion_id, pelicula_id, sala_id, fecha, precio) Sesion
        +eliminar_sesion(sesion_id) None
        +butacas_disponibles(sesion_id) list~str~
        +crear_reserva(sesion_id, butacas, email, nombre) Reserva
        +listar_reservas_por_email(email) list~Reserva~
        +obtener(coleccion, identificador) object
    }

    class Pelicula {
        +id: str
        +nombre: str
        +duracion: int
        +genero: str
        +sinopsis: str
        +poster_url: str
        +trailer_url: str
        +__str__() str
    }
    class Sala {
        +id: str
        +numero: int
        +filas: int
        +columnas: int
        +aforo() int
        +butacas() list~str~
    }
    class Sesion {
        +id: str
        +pelicula_id: str
        +sala_id: str
        +fecha: datetime
        +precio: float
        +butacas_ocupadas: set~str~
        +butaca_libre(butaca: str) bool
        +ocupar_butacas(butacas: list~str~) None
        +__str__() str
    }
    class Cliente {
        +id: str
        +nombre: str
        +email: str
        +__str__() str
    }
    class Reserva {
        +id: str
        +cliente_id: str
        +sesion_id: str
        +cuenta_email: str
        +fecha_reserva: datetime
        +precio_total: float
        +butacas_reservadas: list~str~
    }

    class ValueError {
        <<built-in>>
    }
    class NotFoundError
    class ConflictError

    ValueError <|-- NotFoundError
    ValueError <|-- ConflictError

    CineService "1" o-- "0..*" Pelicula
    CineService "1" o-- "3" Sala
    CineService "1" o-- "0..*" Sesion
    CineService "1" o-- "0..*" Cliente
    CineService "1" o-- "0..*" Reserva

    Pelicula "1" -- "0..*" Sesion : se proyecta en
    Sala "1" -- "0..*" Sesion : alberga
    Sesion "1" -- "0..*" Reserva : tiene
    Cliente "1" -- "1..*" Reserva : realiza

    CineService ..> NotFoundError : lanza
    CineService ..> ConflictError : lanza
```

### 4.2 Contratos de la API y persistencia (`backend/app`)

Aquí está la mayor parte de la herencia del proyecto:

- **Esquemas Pydantic**: todos heredan de `Schema` (que hereda de `BaseModel`), y las
  salidas amplían las entradas: `PeliculaOutput` hereda de `PeliculaInput`,
  `SesionOutput` de `SesionInput` y `ReservaCreadaOutput` de `ReservaOutput`.
- **Tablas SQLAlchemy**: todas heredan de `Base` (`DeclarativeBase`).
- **Asociaciones**: las claves foráneas de las tablas. Una reserva puede estar
  vinculada `0..1` a una cuenta (`cuenta_email`); las compras como invitado no lo están.
- `ButacaReservadaDB` tiene clave compuesta `(sesion_id, butaca)`, que impide vender
  dos veces la misma butaca de una sesión.

```mermaid
classDiagram
    direction TB

    class BaseModel {
        <<Pydantic>>
    }
    class Schema {
        +model_config: ConfigDict
    }
    class PeliculaInput {
        +nombre: str
        +duracion: int
        +genero: str
        +sinopsis: str
        +poster_url: str
        +trailer_url: str
        +enlace_seguro(value, info) str
    }
    class PeliculaOutput {
        +id: str
    }
    class SesionInput {
        +pelicula_id: str
        +sala_id: str
        +fecha: datetime
        +precio: float
        +fecha_local(value) datetime
        +precio_valido(value) float
        +centimos(value) float
    }
    class SesionOutput {
        +id: str
        +butacas_ocupadas: list~str~
    }
    class ReservaInput {
        +sesion_id: str
        +butacas: list~str~
        +email: EmailStr
        +nombre: str
    }
    class ReservaOutput {
        +id: str
        +cliente_id: str
        +sesion_id: str
        +fecha_reserva: datetime
        +precio_total: float
        +butacas_reservadas: list~str~
    }
    class ReservaCreadaOutput {
        +access_token: str
        +token_type: str = "bearer"
    }
    class UsuarioInput {
        +email: EmailStr
        +nombre: str
        +password: str
    }
    class UsuarioOutput {
        +email: EmailStr
        +nombre: str
        +role: str
    }
    class Token {
        +access_token: str
        +token_type: str = "bearer"
    }

    BaseModel <|-- Schema
    Schema <|-- PeliculaInput
    PeliculaInput <|-- PeliculaOutput
    Schema <|-- SesionInput
    SesionInput <|-- SesionOutput
    Schema <|-- ReservaInput
    Schema <|-- ReservaOutput
    ReservaOutput <|-- ReservaCreadaOutput
    Schema <|-- UsuarioInput
    Schema <|-- UsuarioOutput
    Schema <|-- Token

    class Base {
        <<DeclarativeBase>>
    }
    class UsuarioDB {
        +email: str PK
        +nombre: str
        +hashed_password: str
        +role: str
    }
    class PeliculaDB {
        +id: str PK
        +nombre: str
        +duracion: int
        +genero: str
        +sinopsis: str
        +poster_url: str
        +trailer_url: str
    }
    class SalaDB {
        +id: str PK
        +numero: int
        +filas: int
        +columnas: int
    }
    class SesionDB {
        +id: str PK
        +pelicula_id: str FK
        +sala_id: str FK
        +fecha: datetime
        +precio: float
    }
    class ClienteDB {
        +id: str PK
        +nombre: str
        +email: str
    }
    class ReservaDB {
        +id: str PK
        +cliente_id: str FK
        +sesion_id: str FK
        +cuenta_email: str FK
        +fecha_reserva: datetime
        +precio_total: float
        +butacas_reservadas: JSON
    }
    class ButacaReservadaDB {
        +sesion_id: str PK, FK
        +butaca: str PK
        +reserva_id: str FK
    }

    Base <|-- UsuarioDB
    Base <|-- PeliculaDB
    Base <|-- SalaDB
    Base <|-- SesionDB
    Base <|-- ClienteDB
    Base <|-- ReservaDB
    Base <|-- ButacaReservadaDB

    PeliculaDB "1" -- "0..*" SesionDB
    SalaDB "1" -- "0..*" SesionDB
    SesionDB "1" -- "0..*" ReservaDB
    ClienteDB "1" -- "1..*" ReservaDB
    UsuarioDB "0..1" -- "0..*" ReservaDB : cuenta_email
    ReservaDB "1" -- "1..*" ButacaReservadaDB
    SesionDB "1" -- "0..*" ButacaReservadaDB
```

---

## 5. Diagramas de actividad

Notación: círculo lleno = inicio, círculo doble = fin, rectángulo redondeado =
actividad, rombo = decisión con guardas, barra negra = bifurcación o unión de
actividades en paralelo.

### 5.1 Proceso general del sistema

Al abrir la web, el frontend pide en paralelo películas, salas y sesiones
(`Promise.all` en `loadCatalog`) y espera a las tres antes de mostrar la cartelera.

```mermaid
flowchart TB
    ini(( )):::inicio
    ini --> fork1[ ]:::barra
    fork1 --> p1(["Pedir películas<br/>GET /peliculas"])
    fork1 --> p2(["Pedir salas<br/>GET /salas"])
    fork1 --> p3(["Pedir sesiones<br/>GET /sesiones"])
    p1 --> join1[ ]:::barra
    p2 --> join1
    p3 --> join1
    join1 --> cart(["Mostrar cartelera<br/>(buscar, filtrar por género)"])

    cart --> d0{"¿Qué quiere hacer?"}

    d0 -- "[comprar]" --> peli(["Ver película y sesiones futuras"])
    peli --> ses(["Elegir sesión"])
    ses --> mapa(["Cargar mapa de butacas<br/>GET /sesiones/{id}/butacas"])
    mapa --> sel(["Seleccionar butacas<br/>y escribir nombre y email"])
    sel --> d1{"¿Datos completos<br/>y email válido?"}
    d1 -- "[no]" --> sel
    d1 -- "[sí]" --> post(["Enviar compra<br/>POST /reservas"])
    post --> val(["Validar sesión, butacas<br/>y permisos en la API"])
    val --> d2{"Resultado"}
    d2 -- "[409: butaca ocupada]" --> refr(["Actualizar mapa<br/>y avisar de butacas perdidas"])
    refr --> sel
    d2 -- "[4xx: otro error]" --> err(["Mostrar error"])
    err --> sel
    d2 -- "[201 Created]" --> guardar(["Guardar reserva y butacas<br/>(una transacción)"])
    guardar --> entrada(["Mostrar entrada con código<br/>y guardar token de reserva"])
    entrada --> fin((( ))):::fin

    d0 -- "[consultar reservas]" --> d3{"¿Tiene cuenta?"}
    d3 -- "[sí]" --> login1(["Iniciar sesión<br/>POST /token"])
    login1 --> mis(["Ver Mis reservas<br/>GET /mis-reservas"])
    d3 -- "[no, invitado]" --> tok(["Abrir entrada con<br/>el token de la reserva"])
    mis --> fin
    tok --> fin

    d0 -- "[gestionar, admin]" --> login2(["Iniciar sesión<br/>POST /token"])
    login2 --> d4{"¿Rol admin?"}
    d4 -- "[no]" --> den(["403: sin permisos"])
    den --> fin
    d4 -- "[sí]" --> gest(["Alta, edición o baja de<br/>películas y sesiones"])
    gest --> reglas(["Comprobar reglas: solapes,<br/>sesiones con reservas..."])
    reglas --> fin

    classDef inicio fill:#000,stroke:#000,color:#000
    classDef fin fill:#000,stroke:#000,stroke-width:4px,color:#000
    classDef barra fill:#000,stroke:#000,color:#000
```

### 5.2 Arranque del sistema

Al iniciar la API (`lifespan` en `app/main.py`) se valida la configuración, se crea
la base de datos y se dejan listos el administrador inicial y las tres salas fijas.

```mermaid
flowchart TB
    ini(( )):::inicio
    ini --> c1(["Leer backend/.env<br/>(configure_security)"])
    c1 --> d1{"¿JWT_SECRET ≥ 32 car.,<br/>ADMIN_EMAIL y hash bcrypt válidos?"}
    d1 -- "[no]" --> e1(["RuntimeError:<br/>la API no arranca"])
    e1 --> fin1((( ))):::fin
    d1 -- "[sí]" --> c2(["Crear motor SQLite<br/>(DATABASE_URL)"])
    c2 --> c3(["Crear tablas y añadir<br/>columnas nuevas si faltan"])
    c3 --> d2{"¿Existe el<br/>administrador?"}
    d2 -- "[no]" --> c4(["Crear administrador<br/>con el hash de .env"])
    d2 -- "[sí]" --> m1[ ]:::merge
    c4 --> m1
    m1 --> d3{"¿Hay salas<br/>guardadas?"}
    d3 -- "[no, primer arranque]" --> c5(["Crear salas 1 (8×6),<br/>2 (6×7) y 3 (10×5)"])
    d3 -- "[sí]" --> m2[ ]:::merge
    c5 --> m2
    m2 --> c6(["Atender peticiones HTTP"])
    c6 --> fin2((( ))):::fin

    classDef inicio fill:#000,stroke:#000,color:#000
    classDef fin fill:#000,stroke:#000,stroke-width:4px,color:#000
    classDef merge fill:#fff,stroke:#000
```

---

## 6. Diagramas de estado

### 6.1 Sesión

Una sesión solo puede modificarse o eliminarse mientras no tiene reservas, y deja
de admitir compras en cuanto empieza.

```mermaid
stateDiagram-v2
    [*] --> SinReservas : crear_sesion() [película y sala existen, fecha futura, sin solape]

    SinReservas : Programada sin reservas
    SinReservas : do / admite reservas, edición y borrado
    ConReservas : Programada con reservas
    ConReservas : do / admite reservas, sin edición ni borrado
    Completa : Completa
    Completa : do / todas las butacas ocupadas (aforo)
    Comenzada : Comenzada
    Comenzada : do / rechaza compras (409)

    SinReservas --> SinReservas : actualizar_sesion()
    SinReservas --> [*] : eliminar_sesion()
    SinReservas --> ConReservas : crear_reserva() [quedan butacas libres]
    SinReservas --> Completa : crear_reserva() [ocupa todo el aforo]
    ConReservas --> ConReservas : crear_reserva() [quedan butacas libres]
    ConReservas --> Completa : crear_reserva() [ocupa las últimas butacas]
    SinReservas --> Comenzada : llega la fecha y hora
    ConReservas --> Comenzada : llega la fecha y hora
    Completa --> Comenzada : llega la fecha y hora
    Comenzada --> [*]
```

### 6.2 Butaca de una sesión (en el mapa del frontend)

```mermaid
stateDiagram-v2
    [*] --> Libre : se programa la sesión

    Libre : Libre
    Libre : do / se muestra disponible
    Seleccionada : Seleccionada
    Seleccionada : do / suma el precio al total
    Ocupada : Ocupada
    Ocupada : do / se muestra deshabilitada

    Libre --> Seleccionada : clic / teclado
    Seleccionada --> Libre : clic de nuevo
    Seleccionada --> Ocupada : POST /reservas → 201
    Seleccionada --> Ocupada : otra compra la ocupa (409 o «Actualizar») / aviso
    Libre --> Ocupada : otra compra la ocupa
    Ocupada --> [*] : la sesión comienza
    Libre --> [*] : la sesión comienza
```

### 6.3 Sesión de usuario en el frontend (token JWT)

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Anonimo

    Anonimo : Anónimo (invitado)
    Anonimo : do / consulta y compra sin token
    Usuario : Autenticado como usuario
    Usuario : do / compra con su email y ve Mis reservas
    Admin : Autenticado como administrador
    Admin : do / gestiona películas y sesiones

    Anonimo --> Usuario : POST /token → 200 [role = usuario]
    Anonimo --> Admin : POST /token → 200 [role = admin]
    Usuario --> Anonimo : cerrar sesión o token caducado (30 min)
    Admin --> Anonimo : cerrar sesión o token caducado (30 min)
```

---

## 7. Diagrama de flujo de datos: compra de entradas

Perspectiva funcional: cada burbuja es una transformación de los datos y los
cilindros son los almacenes (tablas SQLite).

```mermaid
flowchart LR
    C["👤 Cliente"]

    P1(("1. Validar<br/>datos de compra"))
    P2(("2. Comprobar<br/>sesión y butacas"))
    P3(("3. Identificar<br/>cliente"))
    P4(("4. Calcular total<br/>y crear reserva"))
    P5(("5. Emitir token<br/>de reserva"))

    D1[("sesiones")]
    D2[("salas")]
    D3[("butacas_reservadas")]
    D4[("clientes")]
    D5[("reservas")]

    C -- "sesion_id, butacas,<br/>email, nombre" --> P1
    P1 -- "datos normalizados" --> P2
    D1 -- "fecha, precio, sala_id" --> P2
    D2 -- "filas × columnas" --> P2
    D3 -- "butacas ocupadas" --> P2
    P2 -- "butacas libres, precio" --> P3
    D4 -- "cliente por email" --> P3
    P3 -- "nuevo cliente" --> D4
    P3 -- "cliente_id" --> P4
    P4 -- "reserva" --> D5
    P4 -- "sesion_id + butaca" --> D3
    P4 -- "reserva_id" --> P5
    P5 -- "entrada y token (90 días)" --> C
    P2 -. "error 404 / 409 / 422" .-> C
```

---

## 8. Diagrama de componentes (vista de desarrollo)

Arquitectura en capas: el frontend solo habla con la API REST; la API separa la capa
HTTP (`app`) del dominio (`cine`), y `crud.py` es el adaptador entre el dominio y
SQLAlchemy.

```mermaid
flowchart TB
    subgraph FE["frontend (HTML + CSS + JS nativo)"]
        app_js["app.js<br/>enrutador por hash"]
        views["views/<br/>cartelera · pelicula · sesion<br/>reserva · misreservas · gestion"]
        comps["components.js · utils.js"]
        api_js["api.js<br/>cliente REST y tokens"]
        app_js --> views
        views --> comps
        views --> api_js
    end

    subgraph BE["backend"]
        subgraph APP["app (capa HTTP)"]
            main_py["main.py<br/>endpoints FastAPI"]
            schemas["schemas.py<br/>contratos Pydantic"]
            security["security.py<br/>JWT HS256 y bcrypt"]
            deps["dependencies.py<br/>get_cine_service"]
            crud["crud.py<br/>load_service / save_service"]
            models["models.py<br/>tablas SQLAlchemy"]
            database["database.py<br/>motor e inicialización"]
        end
        subgraph DOM["cine (dominio)"]
            service["services/cine_service.py<br/>CineService"]
            errors["services/errors.py"]
            dmodels["models/<br/>Pelicula · Sala · Sesion<br/>Cliente · Reserva"]
        end
    end

    db[("SQLite")]

    api_js -- "HTTP JSON /api/..." --> main_py
    main_py --> schemas
    main_py --> security
    main_py --> deps
    deps --> crud
    crud --> models
    crud --> dmodels
    main_py --> service
    service --> dmodels
    service --> errors
    security --> models
    database --> models
    models --> db
```

---

## 9. Diagrama de despliegue (vista física)

Con `docker compose up --build` se levantan dos contenedores. nginx sirve la web y
reenvía `/api/` al backend, así el navegador no necesita CORS. La base SQLite vive en
el volumen `cine-data` y se conserva aunque se recreen los contenedores.

```mermaid
flowchart LR
    subgraph PC["Equipo del usuario"]
        nav["Navegador web"]
        sim["Script de simulación<br/>(Python estándar)"]
    end

    subgraph HOST["Host Docker (docker compose)"]
        subgraph CF["Contenedor cine-frontend<br/>nginx · puerto 8080→80"]
            static["Ficheros estáticos<br/>index.html, js, css"]
            proxy["Proxy /api/ → backend:8000"]
        end
        subgraph CB["Contenedor cine-backend<br/>Python 3.12 slim · puerto 8000"]
            uvicorn["Uvicorn + FastAPI<br/>(usuario sin privilegios)"]
        end
        vol[("Volumen cine-data<br/>/app/data/cine.db")]
        envf["backend/.env<br/>(env_file, fuera de la imagen)"]
    end

    ext["🌐 MoviePosterDB / YouTube"]

    nav -- "HTTP :8080" --> static
    nav -- "HTTP :8080/api" --> proxy
    proxy -- "HTTP red interna" --> uvicorn
    sim -- "HTTP :8000" --> uvicorn
    uvicorn -- "SQLite" --> vol
    envf -. "variables de entorno" .-> uvicorn
    nav -. "HTTPS" .-> ext
```
