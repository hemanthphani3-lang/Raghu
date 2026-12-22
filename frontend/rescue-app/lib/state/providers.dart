import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../auth/auth_controller.dart';
import '../models/rescue_models.dart';
import '../networking/api_client.dart';
import '../services/rescue_services.dart';

final rescueSecureStorageProvider = Provider<RescueSecureStorageService>(
  (ref) => RescueSecureStorageService(),
);

final rescueConnectivityServiceProvider = Provider<RescueConnectivityService>(
  (ref) => RescueConnectivityService(),
);

final rescueTelemetryBoundaryProvider = Provider<RescueLocationTelemetryBoundary>(
  (ref) => PhaseTwoTelemetryPlaceholder(),
);

final rescueApiClientProvider = Provider<RescueApiClient>((ref) {
  return RescueApiClient(
    getAccessToken: () => SupabaseBootstrap.clientOrNull?.auth.currentSession?.accessToken,
  );
});

final rescueAuthRepositoryProvider = Provider<RescueAuthRepository>((ref) {
  return SupabaseRescueAuthRepository(
    ref.read(rescueApiClientProvider),
    ref.read(rescueSecureStorageProvider),
  );
});

final rescueAuthProvider = StateNotifierProvider<RescueAuthNotifier, RescueAuthState>((ref) {
  return RescueAuthNotifier(ref.read(rescueAuthRepositoryProvider));
});

final rescueConnectivityProvider = StreamProvider<bool>(
  (ref) => ref.read(rescueConnectivityServiceProvider).watchOnlineStatus(),
);

final rescueBackendHealthProvider = FutureProvider<AppHealthStatus>(
  (ref) => ref.read(rescueApiClientProvider).fetchRootHealth(),
);
