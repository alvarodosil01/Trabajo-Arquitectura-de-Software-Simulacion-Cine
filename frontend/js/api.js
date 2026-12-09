// Cliente de la API REST del cine. Todas las llamadas pasan por request().

const BASE = (window.CINE_API_BASE ?? '/api').replace(/\/$/, '');
const TOKEN_KEY = 'cine_admin_token';
const RESERVAS_KEY = 'cine_reservas_tokens';
export const getToken = () => sessionStorage.getItem(TOKEN_KEY);
export const logout = () => sessionStorage.removeItem(TOKEN_KEY);
function leerReservasTokens() {
  try { return JSON.parse(localStorage.getItem(RESERVAS_KEY) || '[]'); }
  catch { return []; }
}
function guardarReservaToken(id, email, token) {
  const reservas = leerReservasTokens().filter((r) => r.id !== id);
  reservas.push({ id, email: email.trim().toLowerCase(), token });
  localStorage.setItem(RESERVAS_KEY, JSON.stringify(reservas));
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const CAMPOS = {
  nombre: 'Nombre', duracion: 'Duración', genero: 'Género', fecha: 'Fecha',
  precio: 'Precio', email: 'Email', butacas: 'Butacas', pelicula_id: 'Película',
  sala_id: 'Sala', sesion_id: 'Sesión',
};

// FastAPI devuelve `detail` como texto (errores de negocio) o como lista (422).
function mensajeDe(detail, status) {
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((e) => {
        const campo = CAMPOS[e.loc?.[e.loc.length - 1]] ?? e.loc?.slice(1).join('.') ?? '';
        const msg = String(e.msg ?? 'valor no válido').replace(/^Value error, /, '');
        return campo ? `${campo}: ${msg}` : msg;
      })
      .join(' · ');
  }
  if (status === 503) return 'La base de datos no está disponible. Inténtalo de nuevo en unos segundos.';
  if (status === 404) return 'No se ha encontrado lo que buscabas.';
  return `Error inesperado del servidor (${status}).`;
}

async function request(path, { method = 'GET', body, params, token, form = false } = {}) {
  let url = BASE + path;
  if (params) {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''),
    ).toString();
    if (qs) url += `?${qs}`;
  }

  let res;
  try {
    const headers = {};
    if (body !== undefined) headers['Content-Type'] = form ? 'application/x-www-form-urlencoded' : 'application/json';
    if (token) headers.Authorization = `Bearer ${token}`;
    res = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : form ? new URLSearchParams(body) : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'No se puede conectar con el servidor. Comprueba que el backend está en marcha.');
  }

  if (res.status === 204) return null;

  let data = null;
  try {
    data = await res.json();
  } catch {
    /* respuesta sin JSON */
  }
  if (!res.ok) throw new ApiError(res.status, mensajeDe(data?.detail, res.status));
  return data;
}

const enc = encodeURIComponent;

export const api = {
  login: async (email, password) => {
    const data = await request('/token', { method: 'POST', body: { username: email, password }, form: true });
    sessionStorage.setItem(TOKEN_KEY, data.access_token);
    return data;
  },
  cuenta: async () => {
    if (!getToken()) return null;
    try { return await request('/usuarios/me', { token: getToken() }); }
    catch (err) { if (err.status !== 401) throw err; logout(); return null; }
  },
  misReservas: () => request('/mis-reservas', { token: getToken() }),
  // Películas
  peliculas: () => request('/peliculas'),
  pelicula: (id) => request(`/peliculas/${enc(id)}`),
  crearPelicula: (data) => request('/peliculas', { method: 'POST', body: data, token: getToken() }),
  actualizarPelicula: (id, data) => request(`/peliculas/${enc(id)}`, { method: 'PUT', body: data, token: getToken() }),
  eliminarPelicula: (id) => request(`/peliculas/${enc(id)}`, { method: 'DELETE', token: getToken() }),

  // Salas
  salas: () => request('/salas'),

  // Sesiones
  sesiones: (peliculaId) => request('/sesiones', { params: { pelicula_id: peliculaId } }),
  sesion: (id) => request(`/sesiones/${enc(id)}`),
  crearSesion: (data) => request('/sesiones', { method: 'POST', body: data, token: getToken() }),
  actualizarSesion: (id, data) => request(`/sesiones/${enc(id)}`, { method: 'PUT', body: data, token: getToken() }),
  eliminarSesion: (id) => request(`/sesiones/${enc(id)}`, { method: 'DELETE', token: getToken() }),
  butacas: (id) => request(`/sesiones/${enc(id)}/butacas`),

  // Reservas
  crearReserva: async (data) => {
    const reserva = await request('/reservas', { method: 'POST', body: data, token: getToken() });
    if (!getToken()) guardarReservaToken(reserva.id, data.email, reserva.access_token);
    return reserva;
  },
  reservasPorEmail: async (email) => {
    const guardadas = leerReservasTokens().filter((r) => r.email === email.trim().toLowerCase());
    const reservas = await Promise.all(guardadas.map(async (r) => {
      try { return await request(`/reservas/${enc(r.id)}`, { token: r.token }); }
      catch (error) { if ([401, 403, 404].includes(error.status)) return null; throw error; }
    }));
    return reservas.filter(Boolean);
  },
  reserva: (id) => request(`/reservas/${enc(id)}`, { token: leerReservasTokens().find((r) => r.id === id)?.token || getToken() }),
};

// Carga de una vez todo lo que casi todas las pantallas necesitan.
export async function loadCatalog() {
  const [peliculas, salas, sesiones] = await Promise.all([api.peliculas(), api.salas(), api.sesiones()]);
  return {
    peliculas,
    salas,
    sesiones,
    peliculaPorId: new Map(peliculas.map((p) => [p.id, p])),
    salaPorId: new Map(salas.map((s) => [s.id, s])),
  };
}
