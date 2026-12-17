/** One function per backend endpoint used by the client pages. */
import api from './client'

const data = (promise) => promise.then((r) => r.data)

export const authApi = {
  login: (email, password) => data(api.post('/auth/login', { email, password })),
  register: (payload) => data(api.post('/auth/register', payload)),
  me: () => data(api.get('/auth/me')),
}

export const usersApi = {
  updateMe: (payload) => data(api.patch('/users/me', payload)),
  changePassword: (current_password, new_password) =>
    data(api.put('/users/me/password', { current_password, new_password })),
}

export const vehiclesApi = {
  list: () => data(api.get('/vehicles')),
  create: (payload) => data(api.post('/vehicles', payload)),
  update: (id, payload) => data(api.patch(`/vehicles/${id}`, payload)),
  remove: (id) => data(api.delete(`/vehicles/${id}`)),
}

export const locationsApi = {
  list: (params) => data(api.get('/locations', { params })),
  get: (id, params) => data(api.get(`/locations/${id}`, { params })),
  spaces: (id, params) => data(api.get(`/locations/${id}/spaces`, { params })),
  quote: (id, start, end) => data(api.get(`/locations/${id}/quote`, { params: { start, end } })),
}

export const reservationsApi = {
  create: (payload) => data(api.post('/reservations', payload)),
  mine: (params) => data(api.get('/reservations/me', { params })),
  current: () => data(api.get('/reservations/me/current')),
  get: (id) => data(api.get(`/reservations/${id}`)),
  cancel: (id) => data(api.post(`/reservations/${id}/cancel`)),
}

/* ---- administration (ADMIN role; the API enforces it) ---------------------- */
export const adminApi = {
  overview: () => data(api.get('/stats/overview')),
  revenue: (params) => data(api.get('/stats/revenue', { params })),
  locationStats: () => data(api.get('/stats/locations')),
  timeline: (params) => data(api.get('/stats/occupancy-timeline', { params })),
  activity: (limit = 20) => data(api.get('/stats/activity', { params: { limit } })),

  users: (params) => data(api.get('/users', { params })),
  updateUser: (id, payload) => data(api.patch(`/users/${id}`, payload)),
  deleteUser: (id) => data(api.delete(`/users/${id}`)),

  reservations: (params) => data(api.get('/reservations', { params })),
  setReservationStatus: (id, status) => data(api.patch(`/reservations/${id}/status`, { status })),

  locations: () => data(api.get('/locations', { params: { include_inactive: true } })),
  createLocation: (payload) => data(api.post('/locations', payload)),
  updateLocation: (id, payload) => data(api.patch(`/locations/${id}`, payload)),
  deleteLocation: (id) => data(api.delete(`/locations/${id}`)),

  createSpace: (locationId, payload) => data(api.post(`/locations/${locationId}/spaces`, payload)),
  createSpacesBulk: (locationId, payload) => data(api.post(`/locations/${locationId}/spaces/bulk`, payload)),
  updateSpace: (id, payload) => data(api.patch(`/spaces/${id}`, payload)),
  deleteSpace: (id) => data(api.delete(`/spaces/${id}`)),
}

/* ---- AI detection (ADMIN; the backend forwards to the separate AI service) -- */
const blob = (promise) => promise.then((r) => r.data)
export const aiApi = {
  status: () => data(api.get('/ai/status', { timeout: 30000 })),
  cameras: () => data(api.get('/ai/cameras')),
  createCameraLocation: (cameraId, payload) => data(api.post(`/ai/cameras/${cameraId}/location`, payload ?? {})),
  samples: (locationId) => data(api.get('/ai/samples', { params: { location_id: locationId } })),
  sampleImage: (file) => blob(api.get(`/ai/samples/${file}`, { responseType: 'blob' })),
  // CPU inference (YOLO on a video) can take a while: longer timeout than the default
  run: (formData) => data(api.post('/ai/detections', formData, { timeout: 180000 })),
  detections: (params) => data(api.get('/ai/detections', { params })),
  detection: (id) => data(api.get(`/ai/detections/${id}`)),
  detectionImage: (id, kind = 'annotated') =>
    blob(api.get(`/ai/detections/${id}/image`, { params: { kind }, responseType: 'blob' })),
}

/* ---- occupancy prediction & recommendations (public) ----------------------- */
export const predictionsApi = {
  locationForecast: (id, date) => data(api.get(`/locations/${id}/forecast`, { params: { date } })),
  recommendations: (params) => data(api.get('/recommendations', { params })),
  // admin: the model itself
  modelInfo: () => data(api.get('/ai/forecast/info')),
  seriesForecast: (series, date) => data(api.get(`/ai/forecast/${series}`, { params: { date } })),
}
