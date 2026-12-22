import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../core/config/app_env.dart';

class SupabaseBootstrap {
  static bool _initialized = false;

  static Future<void> initializeIfConfigured() async {
    if (_initialized || !AppEnv.isSupabaseConfigured) return;
    await Supabase.initialize(
      url: AppEnv.supabaseUrl,
      publishableKey: AppEnv.supabasePublishableKey,
    );
    _initialized = true;
  }

  static SupabaseClient? get clientOrNull =>
      _initialized ? Supabase.instance.client : null;
}

class RescueConnectivityService {
  RescueConnectivityService({Connectivity? connectivity})
      : _connectivity = connectivity ?? Connectivity();

  final Connectivity _connectivity;

  Stream<bool> watchOnlineStatus() => _connectivity.onConnectivityChanged
      .map((results) => results.any((r) => r != ConnectivityResult.none));
}

class RescueSecureStorageService {
  RescueSecureStorageService({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  static const _lastRoleKey = 'pravah_rescue_last_verified_dept';
  final FlutterSecureStorage _storage;

  Future<void> saveDepartmentHint(String deptId) async {
    await _storage.write(key: _lastRoleKey, value: deptId);
  }

  Future<void> clearAll() async {
    await _storage.delete(key: _lastRoleKey);
  }
}

/// Phase 2 boundary abstractions for Geolocator, MapLibre GL + OSRM navigation,
/// Sqflite mission cache, and Flutter Local Notifications.
abstract class RescueLocationTelemetryBoundary {
  String get telemetryStatusLabel;
}

class PhaseTwoTelemetryPlaceholder implements RescueLocationTelemetryBoundary {
  @override
  String get telemetryStatusLabel =>
      'Background GPS tracking standby (activates in Phase 2)';
}
