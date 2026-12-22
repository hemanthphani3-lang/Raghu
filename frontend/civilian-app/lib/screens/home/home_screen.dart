import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/branding/pravah_brand_logo.dart';
import '../../core/theme/pravah_theme.dart';
import '../../models/report_draft.dart';
import '../../state/providers.dart';
import '../../widgets/civilian_widgets.dart';

class CivilianHomeScreen extends ConsumerStatefulWidget {
  const CivilianHomeScreen({super.key});

  @override
  ConsumerState<CivilianHomeScreen> createState() => _CivilianHomeScreenState();
}

class _CivilianHomeScreenState extends ConsumerState<CivilianHomeScreen> {
  bool _sendingSos = false;

  @override
  void initState() {
    super.initState();
    Future.microtask(() => ref.read(reportSyncProvider.notifier).refreshLocation());
  }

  Future<void> _triggerOneTapSos() async {
    if (_sendingSos) return;
    setState(() => _sendingSos = true);
    try {
      final result = await ref.read(reportSyncProvider.notifier).submitReport(isSos: true);
      if (!mounted) return;
      _showSubmissionOutcomeDialog(result, isSos: true);
    } finally {
      if (mounted) setState(() => _sendingSos = false);
    }
  }

  void _showSubmissionOutcomeDialog(QueuedOfflineReport item, {required bool isSos}) {
    final received = item.syncState == OfflineSyncStatus.received;
    final queued = item.syncState == OfflineSyncStatus.queued;
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        icon: Icon(
          received
              ? Icons.verified_rounded
              : (queued ? Icons.cloud_upload_outlined : Icons.error_outline),
          color: received
              ? PravahColors.operationalGreen
              : (queued ? PravahColors.moderateAmber : PravahColors.emergencyRed),
          size: 34,
        ),
        title: Text(
          received
              ? (isSos ? 'One-Tap SOS Received by PRAVAH' : 'Hazard Report Received')
              : (queued ? 'Saved Offline — Pending Synchronization' : 'Delivery Attention Needed'),
        ),
        content: Text(
          received
              ? 'Server acknowledgement confirmed.\n'
                  'Report ID: ${item.backendReportId ?? item.clientSubmissionId}\n'
                  'Incident Ref: ${item.linkedIncidentId ?? "Pending consolidation"}\n'
                  'Status: ${item.backendProcessingStatus ?? "routed"}\n'
                  '${isSos ? "All five active Visakhapatnam departments were alerted for triage." : ""}'
              : 'Your report has been persisted safely in local offline storage (${item.syncState.label}) and will automatically sync when connectivity is restored.\n'
                  'Client ID: ${item.clientSubmissionId}'
                  '${item.lastError != null ? "\nDetail: ${item.lastError}" : ""}',
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('OK'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(civilianAuthProvider);
    final connectivity = ref.watch(connectivityStreamProvider);
    final syncState = ref.watch(reportSyncProvider);
    final isOnline = connectivity.valueOrNull ?? true;
    final pendingCount = syncState.pendingCount;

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
            tooltip: 'Settings',
            onPressed: () => context.push('/settings'),
            icon: const Icon(Icons.settings_outlined),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Session Identity & Connectivity Strip
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Row(
                  children: [
                    CircleAvatar(
                      backgroundColor: auth.isGuest
                          ? PravahColors.moderateAmberSoft
                          : PravahColors.operationalBlueSoft,
                      child: Icon(
                        auth.isGuest ? Icons.person_outline : Icons.verified_user_outlined,
                        color: auth.isGuest
                            ? PravahColors.moderateAmber
                            : PravahColors.operationalBlue,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            auth.isGuest
                                ? 'Restricted Guest Reporter Session'
                                : (auth.userContext?.fullName ?? 'Authenticated Citizen'),
                            style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                          ),
                          Text(
                            auth.isGuest
                                ? 'Scope: report:submit_restricted (Protected data blocked)'
                                : 'Role: ${auth.userContext?.roleName ?? "Civilian"}',
                            style: const TextStyle(fontSize: 12, color: PravahColors.slate500),
                          ),
                        ],
                      ),
                    ),
                    Chip(
                      label: Text(
                        isOnline ? 'Online' : 'Offline',
                        style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                      ),
                      backgroundColor: isOnline
                          ? PravahColors.operationalGreenSoft
                          : PravahColors.emergencyRedSoft,
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),

            // Prominent One-Tap SOS Control
            Stack(
              alignment: Alignment.centerRight,
              children: [
                OneTapSosCard(onTap: _triggerOneTapSos),
                if (_sendingSos)
                  const Padding(
                    padding: EdgeInsets.only(right: 20),
                    child: SizedBox(
                      width: 24,
                      height: 24,
                      child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2.5),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 16),

            // Live Automatic Location Acquisition Status Card
            Card(
              child: ListTile(
                leading: CircleAvatar(
                  backgroundColor: syncState.latestLocation?.locationUnavailable == true
                      ? PravahColors.moderateAmberSoft
                      : PravahColors.operationalBlueSoft,
                  child: Icon(
                    syncState.latestLocation?.locationUnavailable == true
                        ? Icons.location_off_outlined
                        : Icons.my_location_rounded,
                    color: syncState.latestLocation?.locationUnavailable == true
                        ? PravahColors.moderateAmber
                        : PravahColors.operationalBlue,
                  ),
                ),
                title: const Text(
                  'Location Acquisition Status',
                  style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                ),
                subtitle: Text(
                  syncState.isLocationLoading
                      ? 'Acquiring automatic GPS coordinates...'
                      : (syncState.latestLocation?.statusLabel ??
                          'Automatic GPS ready for emergency submission (no interactive map).'),
                  style: const TextStyle(fontSize: 12),
                ),
                trailing: IconButton(
                  tooltip: 'Refresh GPS',
                  icon: const Icon(Icons.refresh, color: PravahColors.operationalBlue),
                  onPressed: () => ref.read(reportSyncProvider.notifier).refreshLocation(),
                ),
              ),
            ),

            if (pendingCount > 0) ...[
              const SizedBox(height: 12),
              Card(
                color: PravahColors.moderateAmberSoft,
                child: ListTile(
                  leading: const Icon(Icons.sync_problem_outlined, color: PravahColors.moderateAmber),
                  title: Text(
                    '$pendingCount Report(s) Pending Sync',
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                  ),
                  subtitle: const Text(
                    'Saved locally. Will auto-sync when online or tap Sync Now.',
                    style: TextStyle(fontSize: 12),
                  ),
                  trailing: FilledButton.tonal(
                    onPressed: syncState.isSyncing
                        ? null
                        : () => ref.read(reportSyncProvider.notifier).syncPendingReports(),
                    child: Text(syncState.isSyncing ? 'Syncing...' : 'Sync Now'),
                  ),
                ),
              ),
            ],
            const SizedBox(height: 16),

            const Text(
              'Citizen Actions',
              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: PravahColors.slate900),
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
                      child: _NavTile(
                        icon: Icons.report_problem_outlined,
                        color: PravahColors.highOrange,
                        title: 'Report Incident',
                        subtitle: 'Category, photo & notes',
                        onTap: () => context.push('/report'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _NavTile(
                        icon: Icons.history_rounded,
                        color: PravahColors.operationalBlue,
                        title: 'Report History',
                        subtitle: 'Queue & sent reports',
                        onTap: () => context.push('/history'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _NavTile(
                        icon: Icons.notifications_active_outlined,
                        color: PravahColors.moderateAmber,
                        title: 'Notifications',
                        subtitle: 'Status updates',
                        onTap: () => context.push('/notifications'),
                      ),
                    ),
                    SizedBox(
                      width: tileWidth,
                      child: _NavTile(
                        icon: Icons.person_outline_rounded,
                        color: PravahColors.slate700,
                        title: 'Profile & Settings',
                        subtitle: 'Session & connectivity',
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

class _NavTile extends StatelessWidget {
  const _NavTile({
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
              const SizedBox(height: 12),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
                  ),
                  Text(
                    subtitle,
                    style: const TextStyle(fontSize: 12, color: PravahColors.slate500),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
