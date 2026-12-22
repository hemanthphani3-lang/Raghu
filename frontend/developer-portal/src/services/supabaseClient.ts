import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { getDeveloperEnv } from "@/config/env";

let cachedClient: SupabaseClient | null = null;

export function getSupabaseClient(): SupabaseClient | null {
  if (cachedClient) return cachedClient;
  const env = getDeveloperEnv();
  if (!env.isConfigured) return null;
  cachedClient = createClient(env.supabaseUrl, env.supabasePublishableKey, {
    auth: {
      autoRefreshToken: true,
      persistSession: true,
      detectSessionInUrl: true,
    },
  });
  return cachedClient;
}
