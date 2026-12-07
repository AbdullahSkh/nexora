import axios, { AxiosError } from 'axios';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1',
});

// Attach JWT token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('nexora_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Auto-logout on 401 — but not for the login/register calls themselves,
// otherwise a wrong password reloads the page and the error is never shown.
api.interceptors.response.use(
  (res) => res,
  (error: AxiosError) => {
    const url = error.config?.url ?? '';
    const isAuthCall = url.includes('/auth/login') || url.includes('/auth/register');
    if (error.response?.status === 401 && !isAuthCall) {
      localStorage.removeItem('nexora_token');
      if (window.location.pathname !== '/login') window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

/**
 * Extract a human-readable message from any API error.
 * The backend returns two shapes:
 *   - AppException / validation: { error: { code, message, details } }
 *   - FastAPI HTTPException:      { detail: string | ValidationError[] }
 */
export function getErrorMessage(err: unknown, fallback = 'Something went wrong'): string {
  const data = (err as AxiosError<any>)?.response?.data;
  if (!data) {
    if ((err as AxiosError)?.code === 'ERR_NETWORK') return 'Cannot reach the server. Is the backend running?';
    return fallback;
  }
  if (typeof data.detail === 'string') return data.detail;
  if (data.error) {
    const first = Array.isArray(data.error.details) ? data.error.details[0] : null;
    if (first?.msg) {
      const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : '';
      return field ? `${String(field).replace(/_/g, ' ')}: ${first.msg}` : first.msg;
    }
    if (data.error.message) return data.error.message;
  }
  if (typeof data.message === 'string') return data.message;
  return fallback;
}

export default api;
