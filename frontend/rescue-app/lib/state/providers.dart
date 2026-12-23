import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../auth/auth_controller.dart';
import '../models/rescue_models.dart';
import '../networking/api_client.dart';
import '../services/mission_operations_controller.dart';
import '../services/rescue_offline_store.dart';
import '../services/rescue_services.dart';

final rescueSecureStorageProvider = Provider<RescueSecureStorageService>(
  (ref) => RescueSecureStorageService(),
);

final rescueConnectivityServiceProvider = Provider<RescueConnectivityService>(
  (ref) => RescueConnectivityService(),
);

final rescueOfflineStoreProvider = Provider<RescueOfflineStore>(
  (ref) => RescueOfflineStore(),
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

final rescueOperationsProvider =
    StateNotifierProvider<RescueOperationsNotifier, RescueOperationsState>((ref) {
  final notifier = RescueOperationsNotifier(
    api: ref.read(rescueApiClientProvider),
    offlineStore: ref.read(rescueOfflineStoreProvider),
    connectivity: ref.read(rescueConnectivityServiceProvider),
  );
  ref.listen<RescueAuthState>(rescueAuthProvider, (_, next) {
    if (!next.isAuthorized) {
      notifier.stopMissionTracking();
    } else {
      notifier.refreshAll();
    }
  });
  return notifier;
});

final rescueConnectivityProvider = StreamProvider<bool>(
  (ref) => ref.read(rescueConnectivityServiceProvider).watchOnlineStatus(),
);

final rescueBackendHealthProvider = FutureProvider<AppHealthStatus>(
  (ref) => ref.read(rescueApiClientProvider).fetchRootHealth(),
);
