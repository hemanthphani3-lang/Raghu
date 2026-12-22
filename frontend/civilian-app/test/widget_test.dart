import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pravah_civilian_app/auth/auth_controller.dart';
import 'package:pravah_civilian_app/auth/auth_state.dart';
import 'package:pravah_civilian_app/main.dart';
import 'package:pravah_civilian_app/models/api_error.dart';
import 'package:pravah_civilian_app/models/auth_context.dart';
import 'package:pravah_civilian_app/models/report_draft.dart';
import 'package:pravah_civilian_app/networking/api_client.dart';
import 'package:pravah_civilian_app/services/connectivity_service.dart';
import 'package:pravah_civilian_app/services/location_service.dart';
import 'package:pravah_civilian_app/services/offline_queue_service.dart';
import 'package:pravah_civilian_app/state/providers.dart';

class _FakeCivilianAuthRepository implements CivilianAuthRepository {
  CivilianAuthState _state = const CivilianAuthState.unauthenticated();

  @override
  String? currentAccessToken() => _state.guestSession?.accessToken;

  @override
  Future<CivilianAuthState> restoreSession() async => _state;

  @override
  Future<CivilianAuthState> signInWithEmailPassword(String email, String password) async {
    _state = const CivilianAuthState(
      mode: CivilianSessionMode.authenticated,
      userContext: AuthUserContext(
        userId: 'civ-1',
        fullName: 'Test Citizen',
        roleCode: 'civilian',
        roleName: 'Civilian',
        workspaceScope: 'civilian',
        accountStatus: 'active',
        authorizedCapabilities: ['report:submit'],
        email: 'citizen@example.com',
      ),
    );
    return _state;
  }

  @override
  Future<CivilianAuthState> signUpWithEmailPassword(
    String email,
    String password,
    String fullName,
  ) =>
      signInWithEmailPassword(email, password);

  @override
  Future<CivilianAuthState> startRestrictedGuestSession() async {
    _state = const CivilianAuthState(
      mode: CivilianSessionMode.guestRestricted,
      guestSession: GuestSessionPayload(
        guestSessionId: 'guest-uuid-001',
        accessToken: 'guest.jwt.token',
        scope: 'guest',
        authorizedCapabilities: ['report:submit_restricted'],
        expiresAt: '2026-12-23T18:00:00Z',
      ),
    );
    return _state;
  }

  @override
  Future<void> signOut() async {
    _state = const CivilianAuthState.unauthenticated();
  }
}

class _FakeLocationService implements CivilianLocationService {
  @override
  Future<CapturedLocationSnapshot> acquireBestEffortLocation({bool urgent = false}) async {
    return CapturedLocationSnapshot(
      latitude: 17.7118,
      longitude: 83.3025,
      accuracyMeters: 12.0,
      capturedAt: DateTime.utc(2026, 12, 23, 0, 0),
      source: 'gps',
    );
  }
}

class _FakeConnectivityService extends ConnectivityService {
  bool online = true;

  @override
  Stream<bool> watchOnlineStatus() => Stream.value(online);

  @override
  Future<bool> checkIsOnline() async => online;
}

class _FakeCivilianApiClient extends CivilianApiClient {
  _FakeCivilianApiClient() : super(getAccessToken: () => 'guest.jwt.token', dioOverride: Dio());

  final List<String> submittedClientIds = [];
  bool failNextWithNetwork = false;

  @override
  Future<AppHealthStatus> fetchRootHealth() async {
    return const AppHealthStatus(
      status: 'ok',
      service: 'pravah-api',
      version: '0.1.0',
      environment: 'test',
      databaseConfigured: true,
      timestamp: '2026-12-23T00:00:00Z',
    );
  }

  @override
  Future<ReportSubmissionOutcome> submitQueuedReport(QueuedOfflineReport item) async {
    if (failNextWithNetwork) {
      throw const AppApiException(
        code: 'NETWORK_ERROR',
        message: 'Simulated offline network loss.',
        isNetworkError: true,
      );
    }
    submittedClientIds.add(item.clientSubmissionId);
    return ReportSubmissionOutcome(
      report: SubmittedReportRecord(
        id: 'rep-${submittedClientIds.length}',
        clientSubmissionId: item.clientSubmissionId,
        isSos: item.isSos,
        incidentCategory: item.categoryApiValue,
        rawDescription: item.description,
        ingestionStatus: item.isSos ? 'manual_review_required' : 'routed',
        linkedIncidentId: 'inc-001',
        reportedAt: item.reportedAt,
        createdAt: item.reportedAt,
      ),
      incidentId: 'inc-001',
      incidentCode: 'INC-TEST-001',
      clusteringDecision: 'created_new_incident',
      processingStatus: item.isSos ? 'manual_review_required' : 'routed',
    );
  }

  @override
  Future<List<SubmittedReportRecord>> fetchMyReports() async => const [];
}

void main() {
  Widget buildTestApp({
    required _FakeCivilianAuthRepository repo,
    required _FakeCivilianApiClient apiClient,
    required _FakeConnectivityService connectivity,
    required SqfliteOfflineReportStore store,
  }) {
    return ProviderScope(
      overrides: [
        civilianAuthRepositoryProvider.overrideWithValue(repo),
        civilianApiClientProvider.overrideWithValue(apiClient),
        locationServiceProvider.overrideWithValue(_FakeLocationService()),
        connectivityServiceProvider.overrideWithValue(connectivity),
        offlineReportStoreProvider.overrideWithValue(store),
        connectivityStreamProvider.overrideWith((ref) => Stream.value(connectivity.online)),
        backendHealthProvider.overrideWith((ref) => apiClient.fetchRootHealth()),
      ],
      child: const PravahCivilianApp(),
    );
  }

  testWidgets(
      'Civilian app completes Phase 2 One-Tap SOS, standard reporting, offline queue -> received sync, and settings without interactive maps',
      (WidgetTester tester) async {
    final repo = _FakeCivilianAuthRepository();
    final apiClient = _FakeCivilianApiClient();
    final connectivity = _FakeConnectivityService();
    final store = SqfliteOfflineReportStore(useInMemoryFallback: true);

    await tester.pumpWidget(
      buildTestApp(
        repo: repo,
        apiClient: apiClient,
        connectivity: connectivity,
        store: store,
      ),
    );
    await tester.pumpAndSettle();

    // Sign in with Restricted Guest Access
    expect(find.text('Citizen Sign In'), findsOneWidget);
    final guestBtn = find.text('Continue with Restricted Guest Access');
    await tester.ensureVisible(guestBtn);
    await tester.pumpAndSettle();
    await tester.tap(guestBtn);
    await tester.pumpAndSettle();

    // Home screen shows live GPS acquisition & One-Tap SOS without interactive maps
    expect(find.text('Restricted Guest Reporter Session'), findsOneWidget);
    expect(find.text('ONE-TAP SOS'), findsOneWidget);
    expect(find.textContaining('17.7118'), findsOneWidget);
    expect(find.textContaining('MapLibre'), findsNothing);

    // 1. Trigger One-Tap SOS online -> Server ACK confirmed
    await tester.tap(find.text('ONE-TAP SOS'));
    await tester.pumpAndSettle();
    expect(find.text('One-Tap SOS Received by PRAVAH'), findsOneWidget);
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(apiClient.submittedClientIds.length, 1);

    // 2. Simulate offline submission on standard reporting form -> Queued Offline (NOT falsely confirmed)
    connectivity.online = false;
    final reportTile = find.text('Report Incident');
    await tester.ensureVisible(reportTile);
    await tester.pumpAndSettle();
    await tester.tap(reportTile);
    await tester.pumpAndSettle();

    // Empty validation rejects cleanly
    final submitBtn = find.text('Submit Hazard Report');
    await tester.ensureVisible(submitBtn);
    await tester.pumpAndSettle();
    await tester.tap(submitBtn);
    await tester.pumpAndSettle();
    expect(find.textContaining('Select a hazard category'), findsOneWidget);
    await tester.pump(const Duration(seconds: 5));
    await tester.pumpAndSettle();

    // Choose category and submit offline
    final catChip = find.text('Fire / Smoke');
    await tester.ensureVisible(catChip);
    await tester.pumpAndSettle();
    await tester.tap(catChip);
    await tester.pumpAndSettle();
    await tester.ensureVisible(submitBtn);
    await tester.pumpAndSettle();
    await tester.tap(submitBtn);
    await tester.pumpAndSettle();

    expect(find.text('Report Saved Offline (Queued)'), findsOneWidget);
    await tester.tap(find.text('Done'));
    await tester.pumpAndSettle();

    // Return home, bring connectivity back online & sync offline item cleanly
    await tester.pageBack();
    await tester.pumpAndSettle();
    connectivity.online = true;
    final container = ProviderScope.containerOf(tester.element(find.byType(Scaffold).first));
    await container.read(reportSyncProvider.notifier).syncPendingReports();
    await tester.pumpAndSettle();
    expect(apiClient.submittedClientIds.length, 2);

    // Verify Settings backend connectivity & logout
    await tester.tap(find.byTooltip('Settings'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Status: ok (test)'), findsOneWidget);

    final logoutBtn = find.text('Log Out');
    await tester.ensureVisible(logoutBtn);
    await tester.pumpAndSettle();
    await tester.tap(logoutBtn);
    await tester.pumpAndSettle();
    expect(find.text('Citizen Sign In'), findsOneWidget);
  });
}
