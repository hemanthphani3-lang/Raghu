import axios, { type AxiosInstance, type InternalAxiosRequestConfig } from "axios";
import { getPortalEnv } from "@/config/env";
import { normalizeApiError } from "@shared/utils/error-parser";

interface RetryableConfig extends InternalAxiosRequestConfig {
  _retried?: boolean;
}

export interface ApiClientHooks {
  getAccessToken: () => string | null;
  onUnauthorized?: () => void;
}

export function createPravahApiClient(hooks: ApiClientHooks): AxiosInstance {
  const env = getPortalEnv();

  const client = axios.create({
    baseURL: env.apiBaseUrl,
    timeout: 15000,
    headers: {
      "Content-Type": "application/json",
    },
  });

  client.interceptors.request.use((config) => {
    const token = hooks.getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    config.headers["X-Request-ID"] = crypto.randomUUID();
    return config;
  });

  client.interceptors.response.use(
    (response) => response,
    async (error) => {
      const cfg = error?.config as RetryableConfig | undefined;
      const status = error?.response?.status;

      // Single automatic retry for idempotent GET requests hitting transient network blips
      if (!error?.response && cfg && !cfg._retried && cfg.method?.toLowerCase() === "get") {
        cfg._retried = true;
        return client.request(cfg);
      }

      if (status === 401 && hooks.onUnauthorized) {
        hooks.onUnauthorized();
      }

      return Promise.reject(normalizeApiError(error));
    },
  );

  return client;
}
