import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../screens/auth/login_screen.dart';
import '../screens/home/home_screen.dart';
import '../screens/other/other_screens.dart';
import '../screens/report/report_incident_screen.dart';
import '../state/providers.dart';

final civilianRouterProvider = Provider<GoRouter>((ref) {
  final auth = ref.watch(civilianAuthProvider);

  return GoRouter(
    initialLocation: auth.isSignedInOrGuest ? '/home' : '/login',
    redirect: (context, state) {
      final loggedIn = ref.read(civilianAuthProvider).isSignedInOrGuest;
      final atLogin = state.matchedLocation == '/login';
      if (!loggedIn && !atLogin) return '/login';
      if (loggedIn && atLogin) return '/home';
      return null;
    },
    routes: [
      GoRoute(path: '/login', builder: (_, _) => const CivilianLoginScreen()),
      GoRoute(path: '/home', builder: (_, _) => const CivilianHomeScreen()),
      GoRoute(path: '/report', builder: (_, _) => const ReportIncidentScreen()),
      GoRoute(path: '/history', builder: (_, _) => const ReportHistoryScreen()),
      GoRoute(path: '/notifications', builder: (_, _) => const NotificationsScreen()),
      GoRoute(path: '/profile', builder: (_, _) => const ProfileScreen()),
      GoRoute(path: '/settings', builder: (_, _) => const SettingsScreen()),
    ],
  );
});
