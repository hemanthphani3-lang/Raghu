import 'dart:async';
import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:geolocator/geolocator.dart';

import '../models/rescue_models.dart';
import '../networking/api_client.dart';
import 'rescue_offline_store.dart';
import 'rescue_services.dart';

class RescueOperationsState {
  const RescueOperationsState({
    this.missions = const [],
    this.selectedMission,
    this.pendingActions = const [],
    this.notifications = const [],
    this.channels = const [],
    this.isLoading = false,
    this.isTrackingGps = false,
    this.trackingMissionId,
    this.lastKnownPosition,
    this.lastGpsTimestamp,
    this.isGpsStale = false,
    this.statusMessage,
    this.errorMessage,
  });

  final List<RescueMissionRecord> missions;
  final RescueMissionRecord? selectedMission;
  final List<PendingOfflineMissionAction> pendingActions;
  final List<RescueNotificationItem> notifications;
  final List<RescueChannelItem> channels;
  final bool isLoading;
  final bool isTrackingGps;
  final String? trackingMissionId;
  final RescueTeamGpsSnapshot? lastKnownPosition;
  final DateTime? lastGpsTimestamp;
  final bool isGpsStale;
  final String? statusMessage;
  final String? errorMessage;

  RescueOperationsState copyWith({
    List<RescueMissionRecord>? missions,
    RescueMissionRecord? selectedMission,
    List<PendingOfflineMissionAction>? pendingActions,
    List<RescueNotificationItem>? notifications,
    List<RescueChannelItem>? channels,
    bool? isLoading,
    bool? isTrackingGps,
    String? trackingMissionId,
    bool clearTrackingMissionId = false,
    RescueTeamGpsSnapshot? lastKnownPosition,
    DateTime? lastGpsTimestamp,
    bool? isGpsStale,
    String? statusMessage,
    bool clearStatus = false,
    String? errorMessage,
    bool clearError = false,
  }) {
    return RescueOperationsState(
      missions: missions ?? this.missions,
      selectedMission: selectedMission ?? this.selectedMission,
      pendingActions: pendingActions ?? this.pendingActions,
      notifications: notifications ?? this.notifications,
      channels: channels ?? this.channels,
      isLoading: isLoading ?? this.isLoading,
      isTrackingGps: isTrackingGps ?? this.isTrackingGps,
      trackingMissionId: clearTrackingMissionId ? null : (trackingMissionId ?? this.trackingMissionId),
      lastKnownPosition: lastKnownPosition ?? this.lastKnownPosition,
      lastGpsTimestamp: lastGpsTimestamp ?? this.lastGpsTimestamp,
      isGpsStale: isGpsStale ?? this.isGpsStale,
      statusMessage: clearStatus ? null : (statusMessage ?? this.statusMessage),
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
    );
  }
}

class RescueOperationsNotifier extends StateNotifier<RescueOperationsState> {
  RescueOperationsNotifier({
    required RescueApiClient api,
    required RescueOfflineStore offlineStore,
    required RescueConnectivityService connectivity,
  })  : _api = api,
        _store = offlineStore,
        _connectivity = connectivity,
        super(const RescueOperationsState()) {
    _init();
  }

  final RescueApiClient _api;
  final RescueOfflineStore _store;
  final RescueConnectivityService _connectivity;

  Timer? _gpsTimer;
  StreamSubscription<bool>? _connSub;
  bool _syncingQueue = false;

  void _init() {
    Future.microtask(() async {
      final cached = await _store.loadCachedMissions();
      final pending = await _store.loadPendingActions();
      if (mounted) {
        state = state.copyWith(
          missions: cached,
          selectedMission: cached.isNotEmpty ? cached.first : null,
          pendingActions: pending,
        );
      }
      await refreshAll();
    });

    _connSub = _connectivity.watchOnlineStatus().listen((online) {
      if (online) {
        syncPendingActions();
        refreshAll();
      }
    });
  }

  @override
  void dispose() {
    stopMissionTracking();
    _connSub?.cancel();
    super.dispose();
  }

  Future<void> refreshAll() async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final missions = await _api.fetchMissions();
      await _store.cacheMissionList(missions);

      RescueMissionRecord? detailedSelected = state.selectedMission;
      final selectedId = detailedSelected?.id ?? (missions.isNotEmpty ? missions.first.id : null);
      if (selectedId != null) {
        try {
          detailedSelected = await _api.fetchMissionDetail(selectedId);
        } catch (_) {}
      }

      List<RescueNotificationItem> notifs = state.notifications;
      try {
        notifs = await _api.fetchNotifications();
      } catch (_) {}

      List<RescueChannelItem> chans = state.channels;
      try {
        chans = await _api.fetchChannels();
      } catch (_) {}

      final pending = await _store.loadPendingActions();
      state = state.copyWith(
        missions: missions,
        selectedMission: detailedSelected,
        notifications: notifs,
        channels: chans,
        pendingActions: pending,
        isLoading: false,
      );

      // Automatically manage foreground GPS tracking lifecycle
      final activeForTrack = missions.where((m) => m.isActiveForTracking).toList();
      if (activeForTrack.isNotEmpty) {
        final target = activeForTrack.firstWhere(
          (m) => m.id == state.trackingMissionId,
          orElse: () => activeForTrack.first,
        );
        if (state.trackingMissionId != target.id || !state.isTrackingGps) {
          await startMissionTracking(target.id);
        }
      } else if (state.isTrackingGps) {
        stopMissionTracking();
      }
    } on AppApiException catch (e) {
      final cached = await _store.loadCachedMissions();
      final pending = await _store.loadPendingActions();
      state = state.copyWith(
        missions: cached.isNotEmpty ? cached : state.missions,
        pendingActions: pending,
        isLoading: false,
        errorMessage: '${e.message} (showing cached missions if offline)',
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
    }
  }

  void setChannels(List<RescueChannelItem> channels) {
    state = state.copyWith(channels: channels);
  }

  Future<void> selectMission(String missionId) async {
    try {
      final det = await _api.fetchMissionDetail(missionId);
      state = state.copyWith(selectedMission: det, clearError: true);
    } catch (e) {
      final fallback = state.missions.where((m) => m.id == missionId).firstOrNull;
      if (fallback != null) {
        state = state.copyWith(selectedMission: fallback);
      } else {
        state = state.copyWith(errorMessage: e.toString());
      }
    }
  }

  Future<bool> transitionMissionStatus({
    required String missionId,
    required String newStatus,
    required String summary,
    int? casualtiesAssisted,
    Map<String, dynamic>? fieldNotes,
  }) async {
    try {
      final updated = await _api.transitionMissionStatus(
        missionId,
        newStatus: newStatus,
        summary: summary,
        casualtiesAssisted: casualtiesAssisted,
        fieldNotes: fieldNotes,
      );
      state = state.copyWith(
        selectedMission: updated,
        statusMessage: 'Mission ${updated.missionCode} marked "$newStatus".',
        clearError: true,
      );
      if (!updated.isActiveForTracking && state.trackingMissionId == missionId) {
        stopMissionTracking();
      }
      await refreshAll();
      return true;
    } on AppApiException catch (e) {
      if (e.isNetworkError) {
        await _store.enqueueAction(
          actionType: 'status_update',
          missionId: missionId,
          payload: {
            'new_status': newStatus,
            'summary': summary,
            if (casualtiesAssisted != null) 'casualties_assisted': casualtiesAssisted,
            if (fieldNotes != null) 'field_notes': fieldNotes,
          },
        );
        final pending = await _store.loadPendingActions();
        state = state.copyWith(
          pendingActions: pending,
          statusMessage: 'Offline: queued "$newStatus" update locally for auto-sync.',
        );
        if (!const {'assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress'}.contains(newStatus)) {
          stopMissionTracking();
        }
        return true;
      }
      state = state.copyWith(errorMessage: e.message);
      return false;
    }
  }

  Future<void> startMissionTracking(String missionId) async {
    _gpsTimer?.cancel();
    state = state.copyWith(isTrackingGps: true, trackingMissionId: missionId);
    await _sendSingleGpsFix(missionId);
    _gpsTimer = Timer.periodic(const Duration(seconds: 12), (_) {
      final mId = state.trackingMissionId;
      if (mId != null && mounted) {
        Future<void> runPing() async => await _sendSingleGpsFix(mId);
        unawaited(runPing());
      }
    });
  }

  void stopMissionTracking() {
    _gpsTimer?.cancel();
    _gpsTimer = null;
    if (mounted) {
      state = state.copyWith(isTrackingGps: false, clearTrackingMissionId: true);
    }
  }

  Future<void> sendManualGpsPing() async {
    final mId = state.trackingMissionId ?? state.selectedMission?.id;
    if (mId != null) {
      await _sendSingleGpsFix(mId);
    }
  }

  Future<void> _sendSingleGpsFix(String missionId) async {
    try {
      var perm = await Geolocator.checkPermission();
      if (perm == LocationPermission.denied) {
        perm = await Geolocator.requestPermission();
      }
      if (perm == LocationPermission.denied || perm == LocationPermission.deniedForever) {
        state = state.copyWith(
          isGpsStale: true,
          errorMessage: 'Location permission denied — unable to publish live unit GPS.',
        );
        return;
      }

      Position pos;
      bool stale = false;
      try {
        pos = await Geolocator.getCurrentPosition(
          locationSettings: const LocationSettings(
            accuracy: LocationAccuracy.high,
            timeLimit: Duration(seconds: 8),
          ),
        );
      } catch (_) {
        final last = await Geolocator.getLastKnownPosition();
        if (last == null) {
          state = state.copyWith(isGpsStale: true);
          return;
        }
        pos = last;
        stale = true;
      }

      final now = DateTime.now().toUtc();
      try {
        final snap = await _api.sendMissionTelemetry(
          missionId,
          latitude: pos.latitude,
          longitude: pos.longitude,
          accuracyM: pos.accuracy,
          headingDeg: pos.heading >= 0 && pos.heading <= 360 ? pos.heading : null,
          speedMps: pos.speed >= 0 ? pos.speed : null,
          recordedAt: now.toIso8601String(),
        );
        state = state.copyWith(
          lastKnownPosition: snap,
          lastGpsTimestamp: now,
          isGpsStale: stale,
        );
      } on AppApiException catch (e) {
        if (e.isNetworkError) {
          await _store.enqueueAction(
            actionType: 'telemetry',
            missionId: missionId,
            payload: {
              'latitude': pos.latitude,
              'longitude': pos.longitude,
              'accuracy_m': pos.accuracy,
              'recorded_at': now.toIso8601String(),
            },
          );
          final pending = await _store.loadPendingActions();
          state = state.copyWith(
            lastKnownPosition: RescueTeamGpsSnapshot(
              missionId: missionId,
              latitude: pos.latitude,
              longitude: pos.longitude,
              accuracyM: pos.accuracy,
              recordedAt: now.toIso8601String(),
              isStale: true,
            ),
            lastGpsTimestamp: now,
            isGpsStale: true,
            pendingActions: pending,
          );
        }
      }
    } catch (_) {}
  }

  Future<void> syncPendingActions() async {
    if (_syncingQueue) return;
    _syncingQueue = true;
    try {
      final items = await _store.loadPendingActions();
      for (final item in items) {
        if (item.localId == null) continue;
        try {
          final p = jsonDecode(item.payloadJson) as Map<String, dynamic>;
          if (item.actionType == 'status_update') {
            await _api.transitionMissionStatus(
              item.missionId,
              newStatus: p['new_status'].toString(),
              summary: p['summary'].toString(),
              casualtiesAssisted: (p['casualties_assisted'] as num?)?.toInt(),
              fieldNotes: p['field_notes'] as Map<String, dynamic>?,
            );
          } else if (item.actionType == 'telemetry') {
            await _api.sendMissionTelemetry(
              item.missionId,
              latitude: (p['latitude'] as num).toDouble(),
              longitude: (p['longitude'] as num).toDouble(),
              accuracyM: (p['accuracy_m'] as num?)?.toDouble(),
              recordedAt: p['recorded_at']?.toString(),
            );
          }
          await _store.removeAction(item.localId!);
        } catch (e) {
          await _store.markActionFailed(item.localId!, e.toString());
        }
      }
      final remaining = await _store.loadPendingActions();
      if (mounted) {
        state = state.copyWith(pendingActions: remaining);
      }
      if (items.isNotEmpty) {
        await refreshAll();
      }
    } finally {
      _syncingQueue = false;
    }
  }
}
