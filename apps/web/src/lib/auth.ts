import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from './api.ts';

export interface SessionUser {
  id: string;
  tenant_id: string;
  tenant_name?: string | null;
  email: string;
  role: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface SignupPayload {
  email: string;
  password: string;
  tenant_name?: string;
}

export const ME_QUERY_KEY = ['me'] as const;

export function useSession() {
  return useQuery<SessionUser | null>({
    queryKey: ME_QUERY_KEY,
    queryFn: async () => {
      try {
        return await apiFetch<SessionUser>('/me');
      } catch {
        return null;
      }
    },
    retry: false,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: LoginPayload) =>
      apiFetch<SessionUser>('/auth/login', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: (user) => {
      qc.setQueryData(ME_QUERY_KEY, user);
    },
  });
}

export function useSignup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: SignupPayload) =>
      apiFetch<SessionUser>('/auth/signup', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: (user) => {
      qc.setQueryData(ME_QUERY_KEY, user);
    },
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<{ ok: boolean }>('/auth/logout', {
        method: 'POST',
      }),
    onSuccess: () => {
      qc.setQueryData(ME_QUERY_KEY, null);
    },
  });
}
