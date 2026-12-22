export interface DeveloperEnvConfig {
  apiBaseUrl: string;
  supabaseUrl: string;
  supabasePublishableKey: string;
  appEnv: string;
  demoQuickAccessPassword: string;
  isConfigured: boolean;
}

export function getDeveloperEnv(): DeveloperEnvConfig {
  const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
  const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL || "").trim().replace(/\/+$/, "");
  const supabasePublishableKey = (
    import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ||
    import.meta.env.VITE_SUPABASE_ANON_KEY ||
    ""
  ).trim();
  const appEnv = (import.meta.env.VITE_APP_ENV || import.meta.env.MODE || "development").trim();
  const demoQuickAccessPassword = (import.meta.env.VITE_DEMO_QUICK_ACCESS_PASSWORD || "").trim();

  return {
    apiBaseUrl,
    supabaseUrl,
    supabasePublishableKey,
    appEnv,
    demoQuickAccessPassword,
    isConfigured: Boolean(supabaseUrl && supabasePublishableKey),
  };
}
