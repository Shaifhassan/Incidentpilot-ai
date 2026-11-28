import { QueryClient } from "@tanstack/react-query";
import { ApiError } from "../api/client";
export const client = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (count, error) =>
        !(error instanceof ApiError && error.status < 500) && count < 2,
      staleTime: 10000,
    },
    mutations: { retry: false },
  },
});
