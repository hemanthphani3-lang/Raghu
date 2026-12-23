import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme/pravah_theme.dart';
import '../../state/providers.dart';

export 'phase4_rescue_screens.dart'
    show
        DeptCommunicationScreen,
        MissionDetailScreen,
        MissionListScreen,
        MissionNavigationScreen,
        MissionProgressScreen,
        RescueNotificationsScreen,
        ResourceRequestScreen;

class RescueProfileScreen extends ConsumerWidget {
  const RescueProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(rescueAuthProvider).authContext;
    final healthAsync = ref.watch(rescueBackendHealthProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Responder Profile & Diagnostics')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    auth?.fullName ?? 'Rescue Responder',
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 6),
                  Text('Department: ${auth?.departmentName ?? "—"}'),
                  Text('Department ID: ${auth?.departmentId ?? "—"}'),
                  Text('Team: ${auth?.assignedRescueTeam?.teamCode ?? "Unassigned"}'),
                  Text('Role: ${auth?.roleName ?? "—"} (${auth?.roleCode ?? "—"})'),
                  Text('Account Status: ${auth?.accountStatus ?? "—"}'),
                  const SizedBox(height: 10),
                  const Text(
                    'Authorized Capabilities:',
                    style: TextStyle(fontWeight: FontWeight.w700, fontSize: 12),
                  ),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: (auth?.authorizedCapabilities ?? [])
                        .map((c) => Chip(label: Text(c, style: const TextStyle(fontSize: 11))))
                        .toList(),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Card(
            child: ListTile(
              leading: const Icon(Icons.cloud_done_outlined, color: RescueColors.operationalBlue),
              title: const Text('Backend Connectivity (`GET /health`)'),
              subtitle: healthAsync.when(
                data: (h) => Text(
                  'Status: ${h.status} · Env: ${h.environment} · ${ref.read(rescueApiClientProvider).currentBaseUrl}',
                ),
                loading: () => const Text('Checking backend...'),
                error: (e, _) => Text('Unreachable: $e'),
              ),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextButton(
                    onPressed: () async {
                      final ctrl = TextEditingController(
                        text: ref.read(rescueApiClientProvider).currentBaseUrl,
                      );
                      final next = await showDialog<String>(
                        context: context,
                        builder: (ctx) => AlertDialog(
                          title: const Text('Configure Backend URL'),
                          content: TextField(
                            controller: ctrl,
                            decoration: const InputDecoration(
                              hintText: 'http://<HOST_LAN_IP>:8000',
                            ),
                          ),
                          actions: [
                            TextButton(
                              onPressed: () => Navigator.of(ctx).pop(),
                              child: const Text('Cancel'),
                            ),
                            FilledButton(
                              onPressed: () => Navigator.of(ctx).pop(ctrl.text),
                              child: const Text('Apply'),
                            ),
                          ],
                        ),
                      );
                      if (next != null && next.trim().isNotEmpty) {
                        ref.read(rescueApiClientProvider).updateBaseUrl(next);
                        ref.invalidate(rescueBackendHealthProvider);
                      }
                    },
                    child: const Text('URL'),
                  ),
                  IconButton(
                    icon: const Icon(Icons.refresh),
                    onPressed: () => ref.invalidate(rescueBackendHealthProvider),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            style: FilledButton.styleFrom(backgroundColor: RescueColors.emergencyRed),
            onPressed: () {
              ref.read(rescueAuthProvider.notifier).logout();
              context.go('/login');
            },
            icon: const Icon(Icons.logout),
            label: const Text('Sign Out Responder Session'),
          ),
        ],
      ),
    );
  }
}
