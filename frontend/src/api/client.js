/**
 * Axios instance shared by the whole app.
 * - attaches the JWT of the logged-in user
 * - turns error responses into a readable message (err.message)
 * - broadcasts "auth:expired" when the API answers 401 to an authenticated call
 */
import axios from 'axios'

export const TOKEN_KEY = 'sp_token'

const api = axios.create({
  baseURL: `${import.meta.env.VITE_API_URL ?? ''}/api/v1`,
  timeout: 15000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status
    if (status === 401 && error.config?.headers?.Authorization) {
      window.dispatchEvent(new Event('auth:expired'))
    }
    error.message = errorMessage(error)
    error.status = status
    return Promise.reject(error)
  },
)

/** Extract the best human-readable message from an API error. */
export function errorMessage(error) {
  if (!error.response) {
    return error.code === 'ECONNABORTED'
      ? 'The server took too long to answer. Please try again.'
      : 'Cannot reach the server. Check your connection and that the API is running.'
  }
  const detail = error.response.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg
  if (error.response.status >= 500) return 'Unexpected server error. Please try again later.'
  return 'Request failed.'
}

export default api
