import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/config/app_env.dart';
import '../../core/theme/pravah_theme.dart';
import '../../models/report_draft.dart';
import '../../state/providers.dart';

class ReportHistoryScreen extends ConsumerStatefulWidget {
  const ReportHistoryScreen({super.key});

  @override
  ConsumerState<ReportHistoryScreen> createState() => _ReportHistoryScreenState();
}

class _ReportHistoryScreenState extends ConsumerState<ReportHistoryScreen> {
  @override
  void initState() {
    super.initState();
    Future.microtask(() => ref.read(reportSyncProvider.notifier).fetchRemoteHistory());
  }

  Color _syncBadgeColor(OfflineSyncStatus status) {
    switch (status) {
      case OfflineSyncStatus.received:
        return PravahColors.operationalGreenSoft;
      case OfflineSyncStatus.sending:
        return PravahColors.operationalBlueSoft;
      case OfflineSyncStatus.queued:
        return PravahColors.moderateAmberSoft;
      case OfflineSyncStatus.failed:
        return PravahColors.emergencyRedSoft;
    }
  }

  @override
  Widget build(BuildContext context) {
    final syncState = ref.watch(reportSyncProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Report History & Offline Queue'),
        actions: [
          IconButton(
            tooltip: 'Sync Pending',
            onPressed: syncState.isSyncing
                ? null
                : () async {
                    await ref.read(reportSyncProvider.notifier).syncPendingReports();
                    await ref.read(reportSyncProvider.notifier).fetchRemoteHistory();
                  },
            icon: const Icon(Icons.sync),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () async {
          await ref.read(reportSyncProvider.notifier).syncPendingReports();
          await ref.read(reportSyncProvider.notifier).fetchRemoteHistory();
        },
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (syncState.queue.isNotEmpty) ...[
              const Text(
                'Local Offline & Sync Queue',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 8),
              ...syncState.queue.map(
                (item) => Card(
                  margin: const EdgeInsets.only(bottom: 10),
                  child: ListTile(
                    leading: Icon(
                      item.isSos ? Icons.sos_rounded : Icons.assignment_outlined,
                      color: item.isSos
                          ? PravahColors.emergencyRed
                          : PravahColors.operationalBlue,
                    ),
                    title: Text(
                      item.isSos
                          ? 'One-Tap SOS'
                          : (item.categoryApiValue?.replaceAll('_', ' ') ?? 'Multimodal Report'),
                      style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                    ),
                    subtitle: Text(
                      'Status: ${item.syncState.label}\n'
                      'Client ID: ${item.clientSubmissionId.substring(0, 8)}...'
                      '${item.linkedIncidentId != null ? " · Incident: ${item.linkedIncidentId!.substring(0, 8)}..." : ""}'
                      '${item.lastError != null ? "\n${item.lastError}" : ""}',
                      style: const TextStyle(fontSize: 12),
                    ),
                    trailing: Chip(
                      label: Text(item.syncState.label, style: const TextStyle(fontSize: 11)),
                      backgroundColor: _syncBadgeColor(item.syncState),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 16),
            ],
            const Text(
              'Server-Verified Submitted Reports',
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 8),
            if (syncState.remoteReports.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text(
                    'No submitted reports found on the backend for this session yet.',
                    style: TextStyle(fontSize: 13, color: PravahColors.slate500),
                  ),
                ),
              )
            else
              ...syncState.remoteReports.map(
                (rep) => Card(
                  margin: const EdgeInsets.only(bottom: 10),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Icon(
                              rep.isSos ? Icons.sos_rounded : Icons.verified_outlined,
                              color: rep.isSos
                                  ? PravahColors.emergencyRed
                                  : PravahColors.operationalGreen,
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                rep.isSos
                                    ? 'One-Tap SOS${rep.linkedIncidentCode != null ? " (${rep.linkedIncidentCode})" : ""}'
                                    : '${(rep.incidentCategory ?? "unclassified").replaceAll("_", " ").toUpperCase()}${rep.linkedIncidentCode != null ? " · ${rep.linkedIncidentCode}" : ""}',
                                style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                              decoration: BoxDecoration(
                                color: rep.lifecycleStage == 'incident_resolved_or_closed'
                                    ? PravahColors.operationalGreenSoft
                                    : PravahColors.operationalBlueSoft,
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Text(
                                rep.lifecycleLabel,
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  color: rep.lifecycleStage == 'incident_resolved_or_closed'
                                      ? PravahColors.operationalGreen
                                      : PravahColors.operationalBlue,
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        if (rep.rawDescription != null && rep.rawDescription!.isNotEmpty)
                          Text(rep.rawDescription!, style: const TextStyle(fontSize: 12)),
                        const SizedBox(height: 4),
                        Text(
                          'Ingestion: ${rep.ingestionStatus} · Active Units Assigned: ${rep.activeMissionsCount}'
                          '${rep.authorizedEtaMinutes != null ? "\nEstimated Response Arrival: ~${rep.authorizedEtaMinutes} min" : ""}'
                          '${rep.locationUnavailable ? "\nLocation Assistance Flagged" : ""}'
                          '\nReported: ${rep.reportedAt}',
                          style: const TextStyle(fontSize: 11, color: PravahColors.slate500),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class NotificationsScreen extends ConsumerStatefulWidget {
  const NotificationsScreen({super.key});

  @override
  ConsumerState<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends ConsumerState<NotificationsScreen> {
  @override
  void initState() {
    super.initState();
    Future.microtask(() => ref.read(reportSyncProvider.notifier).fetchRemoteHistory());
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(civilianAuthProvider);
    final syncState = ref.watch(reportSyncProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Report Status & Notices'),
        actions: [
          IconButton(
            tooltip: 'Refresh Status',
            onPressed: () => ref.read(reportSyncProvider.notifier).fetchRemoteHistory(),
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.read(reportSyncProvider.notifier).fetchRemoteHistory(),
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Card(
              child: ListTile(
                leading: Icon(
                  auth.isGuest ? Icons.lock_outline : Icons.notifications_active_outlined,
                  color: PravahColors.operationalBlue,
                ),
                title: Text(
                  auth.isGuest
                      ? 'Restricted Guest Session Privacy'
                      : 'Operational Report Progress Notices',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                subtitle: Text(
                  auth.isGuest
                      ? 'Guest reporting sessions receive sanitized lifecycle progress updates only. Pull down to refresh status.'
                      : 'Live sanitized operational response milestones and authorized ETAs appear here without exposing rescue unit locations.',
                ),
              ),
            ),
            const SizedBox(height: 12),
            ...syncState.remoteReports.map(
              (rep) => Card(
                margin: const EdgeInsets.only(bottom: 10),
                child: ListTile(
                  leading: Icon(
                    rep.lifecycleStage == 'incident_resolved_or_closed'
                        ? Icons.verified_rounded
                        : Icons.local_shipping_outlined,
                    color: rep.lifecycleStage == 'incident_resolved_or_closed'
                        ? PravahColors.operationalGreen
                        : PravahColors.operationalBlue,
                  ),
                  title: Text(
                    '${rep.lifecycleLabel}${rep.linkedIncidentCode != null ? " (${rep.linkedIncidentCode})" : ""}',
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                  ),
                  subtitle: Text(
                    'Category: ${(rep.incidentCategory ?? (rep.isSos ? "One-Tap SOS" : "Emergency")).replaceAll("_", " ")}'
                    '${rep.authorizedEtaMinutes != null ? "\nAuthorized Estimated Arrival: ~${rep.authorizedEtaMinutes} min" : ""}'
                    '\nAssigned Response Units: ${rep.activeMissionsCount} · Status: ${rep.linkedIncidentStatus ?? rep.ingestionStatus}',
                    style: const TextStyle(fontSize: 12),
                  ),
                ),
              ),
            ),
            ...syncState.queue.where((q) => q.syncState == OfflineSyncStatus.received && syncState.remoteReports.isEmpty).map(
              (item) => Card(
                margin: const EdgeInsets.only(bottom: 10),
                child: ListTile(
                  leading: const Icon(Icons.check_circle, color: PravahColors.operationalGreen),
                  title: Text(item.isSos ? 'SOS Received by PRAVAH' : 'Report Processed'),
                  subtitle: Text(
                    'Processing status: ${item.backendProcessingStatus ?? "routed"}\n'
                    'Incident ID: ${item.linkedIncidentId ?? "Pending"}',
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(civilianAuthProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Profile & Session')),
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
                    auth.isGuest
                        ? 'Guest Reporting Session'
                        : (auth.userContext?.fullName ?? 'Citizen Profile'),
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 8),
                  if (auth.isGuest) ...[
                    Text('Guest Session ID: ${auth.guestSession?.guestSessionId ?? "—"}'),
                    Text('Scope: ${auth.guestSession?.scope ?? "guest"}'),
                    Text('Expires At: ${auth.guestSession?.expiresAt ?? "—"}'),
                  ] else ...[
                    Text('User ID: ${auth.userContext?.userId ?? "—"}'),
                    Text('Email: ${auth.userContext?.email ?? "—"}'),
                    Text('Role: ${auth.userContext?.roleName ?? "Civilian"}'),
                    Text('Status: ${auth.userContext?.accountStatus ?? "active"}'),
                  ],
                  const SizedBox(height: 16),
                  OutlinedButton.icon(
                    onPressed: () {
                      ref.read(civilianAuthProvider.notifier).logout();
                      context.go('/login');
                    },
                    icon: const Icon(Icons.logout, color: PravahColors.emergencyRed),
                    label: const Text(
                      'Sign Out / Clear Session',
                      style: TextStyle(color: PravahColors.emergencyRed),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final healthAsync = ref.watch(backendHealthProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Settings & Diagnostics')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Column(
              children: [
                ListTile(
                  leading: const Icon(Icons.cloud_done_outlined, color: PravahColors.operationalBlue),
                  title: const Text('Backend Connectivity (`GET /health`)'),
                  subtitle: healthAsync.when(
                    data: (h) => Text('Status: ${h.status} (${h.environment}) — v${h.version}'),
                    loading: () => const Text('Checking FastAPI server...'),
                    error: (err, _) => Text('Offline / Unreachable: $err'),
                  ),
                  trailing: IconButton(
                    icon: const Icon(Icons.refresh),
                    onPressed: () => ref.invalidate(backendHealthProvider),
                  ),
                ),
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.translate_rounded),
                  title: const Text('Language Preference'),
                  subtitle: const Text('English (en) — Flutter Localizations'),
                ),
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.settings_ethernet_rounded),
                  title: const Text('Backend Server URL'),
                  subtitle: Text(
                    'Active: ${ref.read(civilianApiClientProvider).currentBaseUrl} (env: ${AppEnv.appEnv})',
                  ),
                  trailing: TextButton(
                    onPressed: () async {
                      final ctrl = TextEditingController(
                        text: ref.read(civilianApiClientProvider).currentBaseUrl,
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
                        ref.read(civilianApiClientProvider).updateBaseUrl(next);
                        ref.invalidate(backendHealthProvider);
                      }
                    },
                    child: const Text('Change'),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          FilledButton.tonalIcon(
            onPressed: () {
              ref.read(civilianAuthProvider.notifier).logout();
              context.go('/login');
            },
            icon: const Icon(Icons.logout),
            label: const Text('Log Out'),
          ),
        ],
      ),
    );
  }
}
