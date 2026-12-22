import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:pravah_rescue_app/auth/auth_controller.dart';
import 'package:pravah_rescue_app/main.dart';
import 'package:pravah_rescue_app/models/rescue_models.dart';
import 'package:pravah_rescue_app/state/providers.dart';

class _FakeRescueAuthRepository implements RescueAuthRepository {
  RescueAuthState _state = const RescueAuthState.unauthenticated();

  @override
  Future<RescueAuthState> restoreSession() async => _state;

  @override
  Future<RescueAuthState> signInWithEmailPassword(String email, String password) async {
    if (email.startsWith('civilian')) {
      const civCtx = RescuePersonnelAuthContext(
        userId: 'civ-1',
        fullName: 'Civilian Account',
        roleCode: 'civilian',
        roleName: 'Civilian',
        workspaceScope: 'civilian',
        accountStatus: 'active',
        authorizedCapabilities: ['report:submit'],
      );
      _state = const RescueAuthState(
        status: RescueAuthStatus.unauthorizedRole,
        authContext: civCtx,
        errorMessage: 'Access denied: role "Civilian" (civilian) is not authorized rescue personnel.',
      );
      return _state;
    }

    const fireCtx = RescuePersonnelAuthContext(
      userId: 'resc-1',
      fullName: 'K. Srinivas Rao',
      roleCode: 'rescue_personnel',
      roleName: 'Rescue Personnel',
      workspaceScope: 'rescue',
      accountStatus: 'active',
      authorizedCapabilities: ['mission:read_assigned', 'mission:update_assigned'],
      departmentId: '11111111-1111-4111-8111-000000000002',
      departmentName: 'Fire and Emergency Services',
      departmentCode: 'fire_rescue',
      assignedRescueTeam: AssignedRescueTeamInfo(
        id: '91000000-0000-4000-8000-000000000002',
        teamCode: 'SIM-FIRE-TEAM-01',
        name: 'Marripalem Fire & Rescue Squad Alpha (Simulated)',
        status: 'standby',
      ),
      email: 'rescuer.fire@example.com',
    );
    _state = const RescueAuthState(status: RescueAuthStatus.authorized, authContext: fireCtx);
    return _state;
  }

  @override
  Future<void> signOut() async {
    _state = const RescueAuthState.unauthenticated();
  }
}

void main() {
  Widget buildTestApp(_FakeRescueAuthRepository repo) {
    return ProviderScope(
      overrides: [
        rescueAuthRepositoryProvider.overrideWithValue(repo),
        rescueConnectivityProvider.overrideWith((ref) => Stream.value(true)),
        rescueBackendHealthProvider.overrideWith(
          (ref) async => const AppHealthStatus(
            status: 'ok',
            service: 'pravah-api',
            version: '0.1.0',
            environment: 'test',
            databaseConfigured: true,
            timestamp: '2026-12-22T15:30:00Z',
          ),
        ),
      ],
      child: const PravahRescueApp(),
    );
  }

  testWidgets('Rescue app rejects non-rescue roles, binds authorized department from /auth/me, navigates missions, and logs out',
      (WidgetTester tester) async {
    final repo = _FakeRescueAuthRepository();
    await tester.pumpWidget(buildTestApp(repo));
    await tester.pumpAndSettle();

    expect(find.text('Rescue Personnel Sign In'), findsOneWidget);

    // 1. Non-rescue civilian role rejected
    await tester.enterText(find.byType(TextFormField).at(0), 'civilian@example.com');
    await tester.enterText(find.byType(TextFormField).at(1), 'secret123');
    final signInBtn = find.text('Sign In');
    await tester.ensureVisible(signInBtn);
    await tester.tap(signInBtn);
    await tester.pumpAndSettle();

    expect(find.textContaining('Access denied'), findsOneWidget);
    expect(find.text('Rescue Personnel Sign In'), findsOneWidget);

    // 2. Authorized rescue responder logs in and gets backend Fire department + team
    await tester.enterText(find.byType(TextFormField).at(0), 'rescuer.fire@example.com');
    await tester.enterText(find.byType(TextFormField).at(1), 'secret123');
    await tester.ensureVisible(signInBtn);
    await tester.tap(signInBtn);
    await tester.pumpAndSettle();

    expect(find.text('Fire and Emergency Services'), findsOneWidget);
    expect(find.textContaining('SIM-FIRE-TEAM-01'), findsOneWidget);
    expect(find.text('STANDBY'), findsOneWidget);

    // 3. Navigate to Mission List screen
    final missionsBtn = find.text('Mission List');
    await tester.ensureVisible(missionsBtn);
    await tester.tap(missionsBtn);
    await tester.pumpAndSettle();
    expect(find.text('Assigned Missions'), findsOneWidget);

    // 3b. Navigate back and inspect Field Navigation (MapLibre & authorized supporting teams)
    await tester.pageBack();
    await tester.pumpAndSettle();
    final navBtn = find.text('Navigation');
    await tester.ensureVisible(navBtn);
    await tester.tap(navBtn);
    await tester.pumpAndSettle();
    expect(find.text('MapLibre GL & OSRM Turn-by-Turn Navigation'), findsOneWidget);
    expect(find.textContaining('authorized supporting team locations'), findsOneWidget);

    // 4. Navigate to Profile and Logout
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Profile & Logout'));
    await tester.pumpAndSettle();
    expect(find.text('Responder Profile & Diagnostics'), findsOneWidget);

    final logoutBtn = find.text('Sign Out Responder Session');
    await tester.ensureVisible(logoutBtn);
    await tester.tap(logoutBtn);
    await tester.pumpAndSettle();
    expect(find.text('Rescue Personnel Sign In'), findsOneWidget);
  });

  test('RescuePersonnelAuthContext blocks missing department and validates multi-department payloads cleanly', () {
    const missingDept = RescuePersonnelAuthContext(
      userId: 'u1',
      fullName: 'Unassigned',
      roleCode: 'rescue_personnel',
      roleName: 'Rescue Personnel',
      workspaceScope: 'rescue',
      accountStatus: 'active',
      authorizedCapabilities: [],
    );
    expect(missingDept.isAuthorizedRescueUser, isFalse);

    final policeJson = <String, dynamic>{
      'user_id': 'u2',
      'full_name': 'Police Unit Lead',
      'role': {'code': 'rescue_personnel', 'name': 'Rescue Personnel', 'scope': 'rescue'},
      'department_id': '11111111-1111-4111-8111-000000000001',
      'department_name': 'Police Department',
      'account_status': 'active',
      'workspace_scope': 'rescue',
      'authorized_capabilities': ['mission:read_assigned'],
      'profile': {
        'department': {'code': 'police'},
      },
    };
    final parsed = RescuePersonnelAuthContext.fromJson(policeJson);
    expect(parsed.isAuthorizedRescueUser, isTrue);
    expect(parsed.departmentName, 'Police Department');
  });
}
