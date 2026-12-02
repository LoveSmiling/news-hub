import axios from 'axios'
import { ref } from 'vue'

export const accessToken = ref(sessionStorage.getItem('newshub-access') || '')

export function setAccess(token: string) {
  accessToken.value = token
  if (token) sessionStorage.setItem('newshub-access', token)
  else sessionStorage.removeItem('newshub-access')
}

export const api = axios.create({ baseURL: '/api', timeout: 30000 })
api.interceptors.request.use(config => {
  if (accessToken.value) config.headers.Authorization = 'Bearer ' + accessToken.value
  return config
})
api.interceptors.response.use(response => response, error => {
  if (error.response?.status === 401) setAccess('')
  return Promise.reject(error)
})

export async function apiFetch(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers)
  if (accessToken.value) headers.set('Authorization', 'Bearer ' + accessToken.value)
  const response = await fetch('/api' + path, { ...init, headers })
  if (response.status === 401) setAccess('')
  return response
}
