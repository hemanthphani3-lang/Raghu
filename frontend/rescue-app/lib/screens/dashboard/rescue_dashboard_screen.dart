import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/branding/pravah_brand_logo.dart';
import '../../core/theme/pravah_theme.dart';
import '../../state/providers.dart';
import '../../widgets/rescue_widgets.dart';

class RescueDashboardScreen extends ConsumerWidget {
  const RescueDashboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(rescueAuthProvider);
    final ctx = auth.authContext;
    final team = ctx?.assignedRescueTeam;
    final isOnline = ref.watch(rescueConnectivityProvider).valueOrNull ?? true;
    final teamStatus = team?.status ?? (ctx?.accountStatus == 'active' ? 'standby' : 'unavailable');
    final statusColor = availabilityColorForStatus(teamStatus);

    return Scaffold(
      appBar: AppBar(
        title: const PravahBrandLogo(size: 30, darkText: false),
        actions: [
          IconButton(
            tooltip: 'Notifications',
            onPressed: () => context.push('/notifications'),
            icon: const Icon(Icons.notifications_none_rounded),
          ),
          IconButton(
            tooltip: 'Profile & Logout',
            onPressed: () => context.push('/profile'),
            icon: const Icon(Icons.account_circle_outlined),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Backend-Authoritative Department & Personnel Banner (No manual department switching)
            Container(
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(
                color: RescueColors.slate900,
                borderRadius: BorderRadius.circular(16),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          ctx?.departmentName ?? 'Unassigned Department',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 18,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                        decoration: BoxDecoration(
                          color: statusColor.withValues(alpha: 0.2),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: statusColor),
                        ),
                        child: Text(
                          teamStatus.toUpperCase(),
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 11,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Personnel: ${ctx?.fullName ?? "—"} · ${ctx?.roleName ?? "Rescue Personnel"}',
                    style: const TextStyle(color: Color(0xFFE2E8F0), fontSize: 13, fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    team != null
                        ? 'Team: ${team.teamCode} — ${team.name}'
                        : 'Team: No active rescue team assigned yet',
                    style: const TextStyle(color: Color(0xFFCBD5E1), fontSize: 12),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Icon(
                        isOnline ? Icons.wifi_rounded : Icons.wifi_off_rounded,
                        size: 16,
                        color: isOnline ? Colors.lightGreenAccent : Colors.redAccent,
                      ),
                      const SizedBox(width: 6),
                      Text(
                        isOnline ? 'Network Connected' : 'Network Offline',
                        style: const TextStyle(color: Colors.white70, fontSize: 12),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),

            // Assigned Mission Area
            Consumer(
              builder: (context, ref, _) {
                final ops = ref.watch(rescueOperationsProvider);
                final activeCount = ops.missions.where((m) => m.isActiveForTracking).length;
                final pendingCount = ops.pendingActions.length;
                return Card(
                  child: ListTile(
                    contentPadding: const EdgeInsets.all(16),
                    leading: CircleAvatar(
                      backgroundColor: activeCount > 0
                          ? RescueColors.operationalGreenSoft
                          : RescueColors.moderateAmberSoft,
                      child: Icon(
                        activeCount > 0 ? Icons.gps_fixed : Icons.assignment_late_outlined,
                        color: activeCount > 0
                            ? RescueColors.operationalGreen
                            : RescueColors.moderateAmber,
                      ),
                    ),
                    title: Text(
                      activeCount > 0
                          ? '$activeCount Active Mission(s) · ${ops.isTrackingGps ? "Live GPS On" : "Tracking Ready"}'
                          : 'Standby (${ops.missions.length} Total Mission Records)',
                      style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15),
                    ),
                    subtitle: Text(
                      activeCount > 0
                          ? 'Foreground GPS active. Tap Missions to inspect target coordinates, MapLibre route, and lifecycle updates.'
                          : 'Assigned dispatches appear automatically when authorized by ${ctx?.departmentName ?? "command"}.'
                              '${pendingCount > 0 ? "\nPending Offline Sync: $pendingCount" : ""}',
                      style: const TextStyle(fontSize: 13),
                    ),
                    trailing: FilledButton.tonal(
                      onPressed: () => context.push('/missions'),
                      child: const Text('Missions'),
                    ),
                  ),
                );
              },
            ),
            const SizedBox(height: 16),

            const Text(
              'Field Responder Modules',
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: RescueColors.slate900),
            ),
            const SizedBox(height: 10),

            LayoutBuilder(
              builder: (context, constraints) {
                final tileWidth = (constraints.maxWidth - 12) / 2;
                return Wrap(
                  spacing: 12,
                  runSpacing: 12,
                  children: [
                    SizedBox(
                      width: tileWidth,
                      child: _ActionCard(
                        icon: Icons.list_alt_rounded,
                        color: RescueColors.operationalBlue,
                        title: 'Mission List',
                        subtitle: 'Assigned dispatches',
                        onTap: () => context.push('/missions'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _ActionCard(
                        icon: Icons.navigation_outlined,
                        color: RescueColors.operationalGreen,
                        title: 'Navigation',
                        subtitle: 'MapLibre & route',
                        onTap: () => context.push('/navigation'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _ActionCard(
                        icon: Icons.update_rounded,
                        color: RescueColors.highOrange,
                        title: 'Mission Progress',
                        subtitle: 'Field status updates',
                        onTap: () => context.push('/progress'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _ActionCard(
                        icon: Icons.add_box_outlined,
                        color: RescueColors.moderateAmber,
                        title: 'Resource Request',
                        subtitle: 'Additional support',
                        onTap: () => context.push('/resource-request'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _ActionCard(
                        icon: Icons.forum_outlined,
                        color: RescueColors.operationalBlue,
                        title: 'Dept Comms',
                        subtitle: 'Authorized channel',
                        onTap: () => context.push('/communication'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _ActionCard(
                        icon: Icons.badge_outlined,
                        color: RescueColors.slate700,
                        title: 'Profile & Logout',
                        subtitle: 'Auth & capabilities',
                        onTap: () => context.push('/profile'),
                      ),
                    ),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _ActionCard extends StatelessWidget {
  const _ActionCard({
    required this.icon,
    required this.color,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final Color color;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Icon(icon, color: color, size: 28),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
                  Text(subtitle, style: const TextStyle(fontSize: 12, color: RescueColors.slate500)),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
