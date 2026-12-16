import { useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchMe, logout as apiLogout, type User } from "./api";

export function useAuth(): {
  user: User | null | undefined;
  loading: boolean;
  signedIn: (user: User) => void;
  signOut: () => Promise<void>;
} {
  const client = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: fetchMe,
    staleTime: Infinity,
    retry: false,
  });
  return {
    user: me.data,
    loading: me.isPending,
    signedIn: (user) => client.setQueryData(["me"], user),
    signOut: async () => {
      await apiLogout().catch(() => undefined);
      client.clear();
      client.setQueryData(["me"], null);
    },
  };
}
