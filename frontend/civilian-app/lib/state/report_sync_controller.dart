import 'dart:convert';
import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/api_error.dart';
import '../models/report_draft.dart';
import '../networking/api_client.dart';
import '../services/connectivity_service.dart';
import '../services/location_service.dart';
import '../services/offline_queue_service.dart';

String generateClientUuidV4() {
  final rnd = Random.secure();
  final bytes = List<int>.generate(16, (_) => rnd.nextInt(256));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  String hex(int v) => v.toRadixString(16).padLeft(2, '0');
  final h = bytes.map(hex).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20, 32)}';
}

class ReportSyncState {
  const ReportSyncState({
    this.queue = const [],
    this.remoteReports = const [],
    this.latestLocation,
    this.isLocationLoading = false,
    this.isSyncing = false,
    this.lastError,
  });

  final List<QueuedOfflineReport> queue;
  final List<SubmittedReportRecord> remoteReports;
  final CapturedLocationSnapshot? latestLocation;
  final bool isLocationLoading;
  final bool isSyncing;
  final String? lastError;

  int get pendingCount => queue
      .where(
        (r) =>
            r.syncState == OfflineSyncStatus.queued ||
            r.syncState == OfflineSyncStatus.failed ||
            r.syncState == OfflineSyncStatus.sending,
      )
      .length;

  ReportSyncState copyWith({
    List<QueuedOfflineReport>? queue,
    List<SubmittedReportRecord>? remoteReports,
    CapturedLocationSnapshot? latestLocation,
    bool? isLocationLoading,
    bool? isSyncing,
    String? lastError,
    bool clearError = false,
  }) {
    return ReportSyncState(
      queue: queue ?? this.queue,
      remoteReports: remoteReports ?? this.remoteReports,
      latestLocation: latestLocation ?? this.latestLocation,
      isLocationLoading: isLocationLoading ?? this.isLocationLoading,
      isSyncing: isSyncing ?? this.isSyncing,
      lastError: clearError ? null : (lastError ?? this.lastError),
    );
  }
}

class ReportSyncNotifier extends StateNotifier<ReportSyncState> {
  ReportSyncNotifier({
    required CivilianApiClient apiClient,
    required CivilianLocationService locationService,
    required OfflineReportStore offlineStore,
    required ConnectivityService connectivityService,
  })  : _api = apiClient,
        _location = locationService,
        _store = offlineStore,
        _connectivity = connectivityService,
        super(const ReportSyncState()) {
    _hydrateQueue();
  }

  final CivilianApiClient _api;
  final CivilianLocationService _location;
  final OfflineReportStore _store;
  final ConnectivityService _connectivity;

  Future<void> _hydrateQueue() async {
    final stored = await _store.loadAll();
    // Recover any interrupted 'sending' rows safely back to 'queued' on app restart
    final normalized = <QueuedOfflineReport>[];
    for (final item in stored) {
      if (item.syncState == OfflineSyncStatus.sending) {
        final reset = item.copyWith(syncState: OfflineSyncStatus.queued);
        await _store.upsert(reset);
        normalized.add(reset);
      } else {
        normalized.add(item);
      }
    }
    state = state.copyWith(queue: normalized);
  }

  Future<CapturedLocationSnapshot> refreshLocation({bool urgent = false}) async {
    state = state.copyWith(isLocationLoading: true, clearError: true);
    final loc = await _location.acquireBestEffortLocation(urgent: urgent);
    state = state.copyWith(latestLocation: loc, isLocationLoading: false);
    return loc;
  }

  Future<QueuedOfflineReport> submitReport({
    required bool isSos,
    CivilianReportDraft? draft,
    String? clientSubmissionIdOverride,
  }) async {
    final loc = await refreshLocation(urgent: isSos);
    final nowIso = DateTime.now().toUtc().toIso8601String();
    final csid = clientSubmissionIdOverride ?? generateClientUuidV4();

    final queuedItem = QueuedOfflineReport(
      clientSubmissionId: csid,
      isSos: isSos,
      categoryApiValue: isSos ? null : draft?.category?.apiValue,
      description: isSos ? null : (draft?.description.trim().isEmpty ?? true ? null : draft!.description.trim()),
      photoLocalPath: isSos ? null : draft?.photoLocalPath,
      photoName: isSos ? null : draft?.photoName,
      photoMimeType: isSos ? null : draft?.photoMimeType,
      photoBase64: (!isSos && draft?.photoBytes != null && draft!.photoBytes!.isNotEmpty)
          ? base64Encode(draft.photoBytes!)
          : null,
      latitude: loc.latitude,
      longitude: loc.longitude,
      locationAccuracyM: loc.accuracyMeters,
      locationCapturedAt: loc.capturedAt.toIso8601String(),
      locationSource: loc.source,
      isLastKnownLocation: loc.isLastKnownLocation,
      locationUnavailable: loc.locationUnavailable,
      requiresLocationAssistance: loc.requiresLocationAssistance,
      locationUncertaintyNote: loc.uncertaintyNote,
      reportedAt: nowIso,
      syncState: OfflineSyncStatus.queued,
    );

    await _store.upsert(queuedItem);
    state = state.copyWith(queue: [queuedItem, ...state.queue], clearError: true);

    final isOnline = await _connectivity.checkIsOnline();
    if (!isOnline) {
      return queuedItem;
    }
    return _attemptSingleUpload(queuedItem);
  }

  Future<QueuedOfflineReport> _attemptSingleUpload(QueuedOfflineReport item) async {
    final sending = item.copyWith(syncState: OfflineSyncStatus.sending, clearError: true);
    await _replaceInStateAndStore(sending);

    try {
      final outcome = await _api.submitQueuedReport(sending);
      final received = sending.copyWith(
        syncState: OfflineSyncStatus.received,
        backendReportId: outcome.report.id,
        linkedIncidentId: outcome.incidentId ?? outcome.report.linkedIncidentId,
        backendProcessingStatus: outcome.processingStatus,
        clearError: true,
      );
      await _replaceInStateAndStore(received);
      return received;
    } on AppApiException catch (e) {
      final nextState = e.isNetworkError || (e.statusCode ?? 0) >= 500 || e.statusCode == 429
          ? OfflineSyncStatus.queued
          : OfflineSyncStatus.failed;
      final errored = sending.copyWith(
        syncState: nextState,
        retryCount: sending.retryCount + 1,
        lastError: e.message,
      );
      await _replaceInStateAndStore(errored);
      state = state.copyWith(lastError: e.message);
      return errored;
    } catch (e) {
      final errored = sending.copyWith(
        syncState: OfflineSyncStatus.failed,
        retryCount: sending.retryCount + 1,
        lastError: e.toString(),
      );
      await _replaceInStateAndStore(errored);
      state = state.copyWith(lastError: e.toString());
      return errored;
    }
  }

  Future<void> syncPendingReports() async {
    if (state.isSyncing) return;
    final pending = state.queue
        .where((r) => r.syncState == OfflineSyncStatus.queued || r.syncState == OfflineSyncStatus.failed)
        .toList();
    if (pending.isEmpty) return;

    final isOnline = await _connectivity.checkIsOnline();
    if (!isOnline) return;

    state = state.copyWith(isSyncing: true, clearError: true);
    try {
      for (final item in pending.reversed) {
        await _attemptSingleUpload(item);
      }
    } finally {
      state = state.copyWith(isSyncing: false);
    }
  }

  Future<void> fetchRemoteHistory() async {
    try {
      final reports = await _api.fetchMyReports();
      state = state.copyWith(remoteReports: reports, clearError: true);
    } on AppApiException catch (e) {
      state = state.copyWith(lastError: e.message);
    }
  }

  Future<void> _replaceInStateAndStore(QueuedOfflineReport updated) async {
    await _store.upsert(updated);
    final updatedList = [
      for (final item in state.queue)
        if (item.clientSubmissionId == updated.clientSubmissionId) updated else item
    ];
    state = state.copyWith(queue: updatedList);
  }
}
