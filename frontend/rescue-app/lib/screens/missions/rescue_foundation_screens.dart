import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme/pravah_theme.dart';
import '../../state/providers.dart';
import '../../widgets/rescue_widgets.dart';

class MissionListScreen extends ConsumerWidget {
  const MissionListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(rescueAuthProvider).authContext;
    return Scaffold(
      appBar: AppBar(title: const Text('Assigned Missions')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          RescuePhaseTwoNotice(
            title: 'Mission Queue Foundation (${auth?.departmentName ?? "Department"})',
            summary:
                'Supabase RLS restricts mission reads strictly to your rescue team (${auth?.assignedRescueTeam?.teamCode ?? "unassigned"}). Live mission deployment activates in Phase 2.',
            preparedItems: const [
              'Assigned mission list & detail inspection structure ready',
              'Prevented independent mission creation via PostgreSQL RLS',
            ],
          ),
          const SizedBox(height: 16),
          Card(
            child: ListTile(
              title: const Text('Inspect Mission Detail Layout Foundation'),
              subtitle: const Text('Preview structured mission view reserved for Phase 2'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => context.push('/missions/detail'),
            ),
          ),
        ],
      ),
    );
  }
}

class MissionDetailScreen extends StatelessWidget {
  const MissionDetailScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mission Detail Foundation')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          RescuePhaseTwoNotice(
            title: 'Mission Detail Blueprint (Phase 2)',
            summary:
                'Will display target WGS84 coordinates, incident classification summary, dispatch instructions, and assigned unit telemetry.',
            preparedItems: [
              'target_location (GEOGRAPHY Point 4326) aligned',
              'mission_status transitions prepared',
            ],
          ),
        ],
      ),
    );
  }
}

class MissionNavigationScreen extends StatelessWidget {
  const MissionNavigationScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Field Navigation')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          RescuePhaseTwoNotice(
            title: 'MapLibre GL & OSRM Turn-by-Turn Navigation',
            summary:
                'Mission-restricted GIS routing activates in Phase 2. Geographical visibility is strictly limited to authorized assigned operations.',
            preparedItems: [
              'MapLibre GL assigned incident, own team & authorized supporting team locations prepared',
              'Recommended routes, estimated travel distance & arrival time (ETA) boundaries ready',
              'Zero live GPS streaming or unrestricted citywide map browsing active in Phase 1',
            ],
          ),
        ],
      ),
    );
  }
}

class MissionProgressScreen extends StatelessWidget {
  const MissionProgressScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mission Progress')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          RescuePhaseTwoNotice(
            title: 'Field Status Transitions (Phase 2)',
            summary:
                'Step updates (assigned -> acknowledged -> en_route -> on_scene -> in_progress -> completed) will persist to mission_updates.',
            preparedItems: [
              'mission_updates RLS verified for assigned rescue personnel',
            ],
          ),
        ],
      ),
    );
  }
}

class ResourceRequestScreen extends StatelessWidget {
  const ResourceRequestScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Additional Resource Request')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          RescuePhaseTwoNotice(
            title: 'Field Backup & Equipment Escalation (Phase 2)',
            summary:
                'Requests route to your home department dispatcher before interdepartmental sharing.',
          ),
        ],
      ),
    );
  }
}

class DeptCommunicationScreen extends ConsumerWidget {
  const DeptCommunicationScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(rescueAuthProvider).authContext;
    return Scaffold(
      appBar: AppBar(title: const Text('Departmental Communication')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          RescuePhaseTwoNotice(
            title: 'Authorized Comms Channel (${auth?.departmentName ?? "Department"})',
            summary:
                'Supabase Realtime channels for mission & departmental messaging activate in Phase 2.',
            preparedItems: const [
              'is_channel_member PostgreSQL RLS enforced',
              'messages table registered in supabase_realtime publication',
            ],
          ),
        ],
      ),
    );
  }
}

class RescueNotificationsScreen extends StatelessWidget {
  const RescueNotificationsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Field Notifications')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          RescuePhaseTwoNotice(
            title: 'Mission Assignment & Alert Inbox (Phase 2)',
            summary: 'Realtime mission dispatches and local notifications activate in Phase 2.',
          ),
        ],
      ),
    );
  }
}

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
