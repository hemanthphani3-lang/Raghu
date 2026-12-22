import 'package:supabase_flutter/supabase_flutter.dart';

import '../core/config/app_env.dart';

class SupabaseBootstrap {
  static bool _initialized = false;

  static bool get isReady => _initialized;

  static Future<void> initializeIfConfigured() async {
    if (_initialized || !AppEnv.isSupabaseConfigured) {
      return;
    }
    await Supabase.initialize(
      url: AppEnv.supabaseUrl,
      publishableKey: AppEnv.supabasePublishableKey,
    );
    _initialized = true;
  }

  static SupabaseClient? get clientOrNull =>
      _initialized ? Supabase.instance.client : null;
}
