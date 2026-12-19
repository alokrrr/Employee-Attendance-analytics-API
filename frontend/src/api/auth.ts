import { api } from './client'
import type { AuthUser, LoginResponse } from '../types'

export async function login(username: string, password: string) {
  const { data } = await api.post<LoginResponse>('/v1/auth/login', {
    username,
    password,
  })
  return data
}

export async function fetchCurrentUser() {
  const { data } = await api.get<AuthUser>('/v1/auth/me')
  return data
}
