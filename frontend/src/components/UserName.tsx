import { useCallback } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api';

const SYSTEM: Record<string, string> = {
  system: 'System',
  deadline_watch: 'Deadline Watch',
};

/** Resolver user id -> display name (falls back to the id, e.g. for unknown Entra object IDs). */
export function useUserName(): (id?: string | null) => string {
  const q = useQuery({
    queryKey: ['user-directory'],
    queryFn: () => api.getUserDirectory(),
    staleTime: 5 * 60_000,
  });
  const dir = q.data;
  return useCallback((id?: string | null) => (id ? (dir?.[id] ?? SYSTEM[id] ?? id) : '–'), [dir]);
}

export function UserName({ id }: { id?: string | null }) {
  const name = useUserName();
  return <>{name(id)}</>;
}
