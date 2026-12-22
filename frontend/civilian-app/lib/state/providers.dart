import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../auth/auth_controller.dart';
import '../auth/auth_state.dart';
import '../models/auth_context.dart';
import '../models/report_draft.dart';
import '../networking/api_client.dart';
import '../services/connectivity_service.dart';
import '../services/location_service.dart';
import '../services/media_picker_service.dart';
import '../services/offline_queue_service.dart';
import '../services/secure_session_service.dart';
import '../services/supabase_service.dart';
import 'report_sync_controller.dart';

final Provider<SecureSessionService> secureSessionServiceProvider =
    Provider<SecureSessionService>((ref) => SecureSessionService());

final Provider<ConnectivityService> connectivityServiceProvider =
    Provider<ConnectivityService>((ref) => ConnectivityService());

final Provider<CivilianLocationService> locationServiceProvider =
    Provider<CivilianLocationService>((ref) => GeolocatorLocationService());

final Provider<CivilianMediaPickerService> mediaPickerServiceProvider =
    Provider<CivilianMediaPickerService>((ref) => ImagePickerMediaService());

final Provider<OfflineReportStore> offlineReportStoreProvider =
    Provider<OfflineReportStore>((ref) => SqfliteOfflineReportStore());

final Provider<CivilianApiClient> civilianApiClientProvider =
    Provider<CivilianApiClient>((ref) {
  final secureStorage = ref.read(secureSessionServiceProvider);
  return CivilianApiClient(
    getAccessToken: () {
      final sbToken = SupabaseBootstrap.clientOrNull?.auth.currentSession?.accessToken;
      if (sbToken != null && sbToken.isNotEmpty) return sbToken;
      return ref.read(civilianAuthProvider).guestSession?.accessToken;
    },
    onUnauthorized: () {
      secureStorage.clearAll();
    },
  );
});

final Provider<CivilianAuthRepository> civilianAuthRepositoryProvider =
    Provider<CivilianAuthRepository>((ref) {
  return SupabaseCivilianAuthRepository(
    ref.read(civilianApiClientProvider),
    ref.read(secureSessionServiceProvider),
  );
});

final StateNotifierProvider<CivilianAuthNotifier, CivilianAuthState> civilianAuthProvider =
    StateNotifierProvider<CivilianAuthNotifier, CivilianAuthState>((ref) {
  return CivilianAuthNotifier(ref.read(civilianAuthRepositoryProvider));
});

final StreamProvider<bool> connectivityStreamProvider = StreamProvider<bool>((ref) {
  final stream = ref.read(connectivityServiceProvider).watchOnlineStatus();
  return stream.map((online) {
    if (online) {
      Future.microtask(() => ref.read(reportSyncProvider.notifier).syncPendingReports());
    }
    return online;
  });
});

final FutureProvider<AppHealthStatus> backendHealthProvider =
    FutureProvider<AppHealthStatus>((ref) async {
  return ref.read(civilianApiClientProvider).fetchRootHealth();
});

final StateNotifierProvider<ReportSyncNotifier, ReportSyncState> reportSyncProvider =
    StateNotifierProvider<ReportSyncNotifier, ReportSyncState>((ref) {
  return ReportSyncNotifier(
    apiClient: ref.read(civilianApiClientProvider),
    locationService: ref.read(locationServiceProvider),
    offlineStore: ref.read(offlineReportStoreProvider),
    connectivityService: ref.read(connectivityServiceProvider),
  );
});

class ReportDraftNotifier extends StateNotifier<CivilianReportDraft> {
  ReportDraftNotifier() : super(const CivilianReportDraft());

  void setCategory(dynamic category) =>
      state = state.copyWith(category: category, clearCategory: category == null);
  void setDescription(String text) => state = state.copyWith(description: text);
  void attachPickedPhoto(PickedHazardPhoto? photo) {
    if (photo == null) {
      state = state.copyWith(clearPhoto: true);
      return;
    }
    state = state.copyWith(
      photoName: photo.filename,
      photoMimeType: photo.mimeType,
      photoBytes: photo.bytes,
      photoLocalPath: photo.localPath,
    );
  }

  void clear() => state = const CivilianReportDraft();
}

final StateNotifierProvider<ReportDraftNotifier, CivilianReportDraft> reportDraftProvider =
    StateNotifierProvider<ReportDraftNotifier, CivilianReportDraft>(
  (ref) => ReportDraftNotifier(),
);
