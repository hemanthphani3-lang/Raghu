import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../screens/auth/login_screen.dart';
import '../screens/dashboard/rescue_dashboard_screen.dart';
import '../screens/missions/rescue_foundation_screens.dart';
import '../state/providers.dart';

final rescueRouterProvider = Provider<GoRouter>((ref) {
  final auth = ref.watch(rescueAuthProvider);

  return GoRouter(
    initialLocation: auth.isAuthorized ? '/dashboard' : '/login',
    redirect: (context, state) {
      final authorized = ref.read(rescueAuthProvider).isAuthorized;
      final atLogin = state.matchedLocation == '/login';
      if (!authorized && !atLogin) return '/login';
      if (authorized && atLogin) return '/dashboard';
      return null;
    },
    routes: [
      GoRoute(path: '/login', builder: (_, _) => const RescueLoginScreen()),
      GoRoute(path: '/dashboard', builder: (_, _) => const RescueDashboardScreen()),
      GoRoute(path: '/missions', builder: (_, _) => const MissionListScreen()),
      GoRoute(path: '/missions/detail', builder: (_, _) => const MissionDetailScreen()),
      GoRoute(path: '/navigation', builder: (_, _) => const MissionNavigationScreen()),
      GoRoute(path: '/progress', builder: (_, _) => const MissionProgressScreen()),
      GoRoute(path: '/resource-request', builder: (_, _) => const ResourceRequestScreen()),
      GoRoute(path: '/communication', builder: (_, _) => const DeptCommunicationScreen()),
      GoRoute(path: '/notifications', builder: (_, _) => const RescueNotificationsScreen()),
      GoRoute(path: '/profile', builder: (_, _) => const RescueProfileScreen()),
    ],
  );
});
