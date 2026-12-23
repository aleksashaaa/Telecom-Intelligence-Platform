import axios, { type AxiosError } from "axios";

interface ApiErrorBody {
  detail?: string;
  code?: string;
}

export class ApiError extends Error {
  status?: number;
  code?: string;

  constructor(message: string, options?: { status?: number; code?: string }) {
    super(message);
    this.name = "ApiError";
    this.status = options?.status;
    this.code = options?.code;
  }
}

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "/",
  timeout: 15_000,
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const body = error.response?.data;
    const detail = body?.detail ?? error.message ?? "Request failed";

    return Promise.reject(
      new ApiError(detail, {
        status: error.response?.status,
        code: body?.code,
      }),
    );
  },
);
