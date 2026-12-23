import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:maplibre_gl/maplibre_gl.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../../core/theme/pravah_theme.dart';
import '../../models/rescue_models.dart';
import '../../services/rescue_services.dart';
import '../../state/providers.dart';

Color _statusColor(String status) {
  switch (status) {
    case 'completed':
      return RescueColors.operationalGreen;
    case 'aborted':
    case 'failed':
    case 'unable_to_respond':
      return RescueColors.emergencyRed;
    case 'en_route':
    case 'on_scene':
    case 'in_progress':
      return RescueColors.operationalBlue;
    case 'acknowledged':
      return RescueColors.moderateAmber;
    default:
      return RescueColors.slate700;
  }
}

class MissionListScreen extends ConsumerWidget {
  const MissionListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ops = ref.watch(rescueOperationsProvider);
    final notifier = ref.read(rescueOperationsProvider.notifier);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Assigned Field Missions'),
        actions: [
          if (ops.pendingActions.isNotEmpty)
            IconButton(
              tooltip: 'Sync ${ops.pendingActions.length} Offline Updates',
              onPressed: notifier.syncPendingActions,
              icon: Badge(
                label: Text('${ops.pendingActions.length}'),
                child: const Icon(Icons.cloud_upload_outlined),
              ),
            ),
          IconButton(
            tooltip: 'Refresh Missions',
            onPressed: notifier.refreshAll,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: notifier.refreshAll,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (ops.isTrackingGps)
              Container(
                margin: const EdgeInsets.only(bottom: 12),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: ops.isGpsStale
                      ? RescueColors.moderateAmberSoft
                      : RescueColors.operationalGreenSoft,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: ops.isGpsStale
                        ? RescueColors.moderateAmber
                        : RescueColors.operationalGreen,
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      ops.isGpsStale ? Icons.gps_not_fixed : Icons.gps_fixed,
                      color: ops.isGpsStale
                          ? RescueColors.moderateAmber
                          : RescueColors.operationalGreen,
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        ops.isGpsStale
                            ? 'Active Mission GPS Stale — last-known coordinate buffered (${ops.lastGpsTimestamp?.toUtc().toIso8601String() ?? "pending"})'
                            : 'Foreground Live GPS Active (${ops.lastKnownPosition?.latitude.toStringAsFixed(4) ?? "..."}, ${ops.lastKnownPosition?.longitude.toStringAsFixed(4) ?? "..."})',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                      ),
                    ),
                    TextButton(
                      onPressed: notifier.sendManualGpsPing,
                      child: const Text('Ping'),
                    ),
                  ],
                ),
              ),
            if (ops.errorMessage != null)
              Card(
                color: RescueColors.emergencyRedSoft,
                margin: const EdgeInsets.only(bottom: 12),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Text(
                    ops.errorMessage!,
                    style: const TextStyle(color: RescueColors.emergencyRed, fontSize: 12),
                  ),
                ),
              ),
            if (ops.missions.isEmpty && !ops.isLoading)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(20),
                  child: Text(
                    'No rescue missions dispatched to your department/team yet. Authorized missions appear here immediately when your department approves deployment in the Departmental Portal.',
                    style: TextStyle(fontSize: 13, color: RescueColors.slate700),
                  ),
                ),
              )
            else
              ...ops.missions.map(
                (m) => Card(
                  margin: const EdgeInsets.only(bottom: 12),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(14),
                    onTap: () async {
                      await notifier.selectMission(m.id);
                      if (context.mounted) context.push('/missions/detail');
                    },
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  '${m.missionCode} · ${m.incidentCode ?? "INCIDENT"}',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w800,
                                    fontSize: 14,
                                    color: RescueColors.slate900,
                                  ),
                                ),
                              ),
                              Chip(
                                label: Text(
                                  m.missionStatus.toUpperCase(),
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 10,
                                    fontWeight: FontWeight.w800,
                                  ),
                                ),
                                backgroundColor: _statusColor(m.missionStatus),
                              ),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(
                            m.incidentTitle ?? m.hazardType ?? 'Emergency Dispatch',
                            style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            'Unit: ${m.resourceCode ?? m.rescueTeamCode ?? "Assigned"} · Priority: ${m.priorityLevel.toUpperCase()}'
                            '${m.urgencyScore != null ? " · Urgency ${m.urgencyScore!.toStringAsFixed(1)}" : ""}',
                            style: const TextStyle(fontSize: 12, color: RescueColors.slate700),
                          ),
                          if (m.estimatedDistanceM != null || m.estimatedDurationS != null)
                            Padding(
                              padding: const EdgeInsets.only(top: 4),
                              child: Text(
                                'OSRM Route: ${m.estimatedDistanceM != null ? "${(m.estimatedDistanceM! / 1000).toStringAsFixed(1)} km" : "—"} · ETA ${m.estimatedDurationS != null ? "${(m.estimatedDurationS! / 60).ceil()} min" : "—"} (${m.routeSource ?? "osrm"})',
                                style: const TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: RescueColors.operationalBlue,
                                ),
                              ),
                            ),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 8,
                            children: [
                              if (m.missionStatus == 'assigned')
                                FilledButton.tonal(
                                  onPressed: () => notifier.transitionMissionStatus(
                                    missionId: m.id,
                                    newStatus: 'acknowledged',
                                    summary: 'Mission acknowledged by field rescue unit.',
                                  ),
                                  child: const Text('Acknowledge'),
                                ),
                              OutlinedButton(
                                onPressed: () async {
                                  await notifier.selectMission(m.id);
                                  if (context.mounted) context.push('/navigation');
                                },
                                child: const Text('Route Map'),
                              ),
                              OutlinedButton(
                                onPressed: () async {
                                  await notifier.selectMission(m.id);
                                  if (context.mounted) context.push('/progress');
                                },
                                child: const Text('Update Status'),
                              ),
                            ],
                          ),
                        ],
                      ),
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

class MissionDetailScreen extends ConsumerWidget {
  const MissionDetailScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ops = ref.watch(rescueOperationsProvider);
    final m = ops.selectedMission ?? ops.missions.firstOrNull;
    final notifier = ref.read(rescueOperationsProvider.notifier);

    return Scaffold(
      appBar: AppBar(title: Text(m?.missionCode ?? 'Mission Detail')),
      body: m == null
          ? const Center(child: Text('Select a mission from the Assigned Missions list.'))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              m.missionCode,
                              style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                            ),
                            Chip(
                              label: Text(
                                m.missionStatus.toUpperCase(),
                                style: const TextStyle(color: Colors.white, fontSize: 11),
                              ),
                              backgroundColor: _statusColor(m.missionStatus),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Text('Incident: ${m.incidentCode ?? "—"} — ${m.incidentTitle ?? "Emergency"}'),
                        Text('Category: ${m.hazardType ?? "—"} · Severity: ${m.severityLevel ?? "—"}'),
                        Text('Urgency Score: ${m.urgencyScore?.toStringAsFixed(1) ?? "Pending"}'),
                        Text('Department: ${m.departmentName ?? "Authorized Department"}'),
                        Text('Resource: ${m.resourceCode ?? "—"} (${m.resourceName ?? "Unit"})'),
                        Text(
                          'Target GPS: ${m.targetLocation.latitude.toStringAsFixed(5)}, ${m.targetLocation.longitude.toStringAsFixed(5)}',
                        ),
                        const Divider(height: 20),
                        const Text('Operational Instructions:', style: TextStyle(fontWeight: FontWeight.w700)),
                        const SizedBox(height: 4),
                        Text(m.instructions ?? 'Respond via safest corridor; follow scene safety protocols.'),
                        if (m.incidentSummary != null && m.incidentSummary!.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          const Text('AI / Dispatch Summary:', style: TextStyle(fontWeight: FontWeight.w700)),
                          Text(m.incidentSummary!),
                        ],
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 10,
                  runSpacing: 10,
                  children: [
                    if (m.missionStatus == 'assigned')
                      FilledButton.icon(
                        onPressed: () => notifier.transitionMissionStatus(
                          missionId: m.id,
                          newStatus: 'acknowledged',
                          summary: 'Mission dispatch acknowledged by unit.',
                        ),
                        icon: const Icon(Icons.check_circle_outline),
                        label: const Text('Acknowledge Dispatch'),
                      ),
                    FilledButton.icon(
                      onPressed: () => context.push('/navigation'),
                      icon: const Icon(Icons.map_outlined),
                      label: const Text('Open MapLibre Route'),
                    ),
                    FilledButton.tonalIcon(
                      onPressed: () => context.push('/progress'),
                      icon: const Icon(Icons.update),
                      label: const Text('Update Lifecycle Progress'),
                    ),
                    OutlinedButton.icon(
                      onPressed: () => context.push('/communication'),
                      icon: const Icon(Icons.forum_outlined),
                      label: const Text('Dept Comms'),
                    ),
                    OutlinedButton.icon(
                      onPressed: () => context.push('/resource-request'),
                      icon: const Icon(Icons.add_box_outlined),
                      label: const Text('Request Backup'),
                    ),
                  ],
                ),
                if (m.updates.isNotEmpty) ...[
                  const SizedBox(height: 16),
                  const Text('Mission Timeline', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                  const SizedBox(height: 8),
                  for (final u in m.updates)
                    Card(
                      margin: const EdgeInsets.only(bottom: 8),
                      child: ListTile(
                        title: Text(u.statusTo.toUpperCase(), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                        subtitle: Text('${u.summary}\n${u.recordedAt}', style: const TextStyle(fontSize: 12)),
                      ),
                    ),
                ],
              ],
            ),
    );
  }
}

class MissionNavigationScreen extends ConsumerStatefulWidget {
  const MissionNavigationScreen({super.key});

  @override
  ConsumerState<MissionNavigationScreen> createState() => _MissionNavigationScreenState();
}

class _MissionNavigationScreenState extends ConsumerState<MissionNavigationScreen> {
  MapLibreMapController? _mapController;
  RescueMissionMapData? _mapData;
  String? _loadError;
  bool _loading = true;

  static final String _osmStyleJson = jsonEncode({
    'version': 8,
    'sources': {
      'osm': {
        'type': 'raster',
        'tiles': ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
        'tileSize': 256,
      },
    },
    'layers': [
      {'id': 'osm-tiles', 'type': 'raster', 'source': 'osm'},
    ],
  });

  @override
  void initState() {
    super.initState();
    Future.microtask(_loadMapData);
  }

  Future<void> _loadMapData() async {
    final ops = ref.read(rescueOperationsProvider);
    final selected = ops.selectedMission ?? ops.missions.firstOrNull;
    if (selected == null) {
      if (mounted) setState(() => _loading = false);
      return;
    }
    try {
      final data = await ref.read(rescueApiClientProvider).fetchRescueMissionMap(selected.id);
      if (mounted) {
        setState(() {
          _mapData = data;
          _loadError = null;
          _loading = false;
        });
        _drawOverlays();
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _mapData = RescueMissionMapData(
            tileAttribution: '© OpenStreetMap contributors',
            mission: selected,
            ownTeamLocation: ops.lastKnownPosition,
          );
          _loadError = 'Using cached coordinates ($e)';
          _loading = false;
        });
        _drawOverlays();
      }
    }
  }

  Future<void> _drawOverlays() async {
    final ctrl = _mapController;
    final data = _mapData;
    if (ctrl == null || data == null) return;
    try {
      await ctrl.clearLines();
      await ctrl.clearCircles();

      final target = data.mission.targetLocation;
      await ctrl.addCircle(
        CircleOptions(
          geometry: LatLng(target.latitude, target.longitude),
          circleRadius: 10.0,
          circleColor: '#DC2626',
          circleStrokeWidth: 3.0,
          circleStrokeColor: '#FFFFFF',
        ),
      );

      final teamLoc = data.ownTeamLocation ?? ref.read(rescueOperationsProvider).lastKnownPosition;
      if (teamLoc != null) {
        await ctrl.addCircle(
          CircleOptions(
            geometry: LatLng(teamLoc.latitude, teamLoc.longitude),
            circleRadius: 9.0,
            circleColor: teamLoc.isStale ? '#D97706' : '#15803D',
            circleStrokeWidth: 3.0,
            circleStrokeColor: '#FFFFFF',
          ),
        );
      }

      if (data.mission.routeCoordinates.length >= 2) {
        await ctrl.addLine(
          LineOptions(
            geometry: data.mission.routeCoordinates
                .map((p) => LatLng(p.latitude, p.longitude))
                .toList(),
            lineColor: data.mission.routeSource == 'osrm_live' ? '#1D4ED8' : '#D97706',
            lineWidth: 5.0,
          ),
        );
      }
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    final ops = ref.watch(rescueOperationsProvider);
    final mission = _mapData?.mission ?? ops.selectedMission ?? ops.missions.firstOrNull;
    final teamGps = _mapData?.ownTeamLocation ?? ops.lastKnownPosition;

    return Scaffold(
      appBar: AppBar(
        title: Text(mission != null ? 'Route: ${mission.missionCode}' : 'Mission Navigation Map'),
        actions: [
          IconButton(
            tooltip: 'Ping GPS & Reload Route',
            onPressed: () async {
              await ref.read(rescueOperationsProvider.notifier).sendManualGpsPing();
              await _loadMapData();
            },
            icon: const Icon(Icons.my_location),
          ),
        ],
      ),
      body: mission == null
          ? const Center(child: Text('No mission selected for route navigation.'))
          : Column(
              children: [
                Container(
                  width: double.infinity,
                  color: Colors.white,
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${mission.incidentCode ?? "Incident"} · ${mission.incidentTitle ?? mission.hazardType ?? ""}',
                        style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        'Distance: ${mission.estimatedDistanceM != null ? "${(mission.estimatedDistanceM! / 1000).toStringAsFixed(2)} km" : "—"} · '
                        'ETA: ${mission.estimatedDurationS != null ? "${(mission.estimatedDurationS! / 60).ceil()} min" : "—"} (${mission.routeSource ?? "osrm"})',
                        style: const TextStyle(fontSize: 12, color: RescueColors.operationalBlue, fontWeight: FontWeight.w700),
                      ),
                      if (teamGps != null)
                        Text(
                          'Team GPS (${teamGps.isStale ? "STALE" : "LIVE"}): ${teamGps.latitude.toStringAsFixed(4)}, ${teamGps.longitude.toStringAsFixed(4)}',
                          style: TextStyle(
                            fontSize: 11,
                            color: teamGps.isStale ? RescueColors.moderateAmber : RescueColors.operationalGreen,
                          ),
                        ),
                      if (_loadError != null)
                        Text(_loadError!, style: const TextStyle(fontSize: 11, color: RescueColors.moderateAmber)),
                    ],
                  ),
                ),
                Expanded(
                  child: Stack(
                    children: [
                      MapLibreMap(
                        initialCameraPosition: CameraPosition(
                          target: LatLng(mission.targetLocation.latitude, mission.targetLocation.longitude),
                          zoom: 13.0,
                        ),
                        styleString: _osmStyleJson,
                        onMapCreated: (c) {
                          _mapController = c;
                        },
                        onStyleLoadedCallback: () {
                          _drawOverlays();
                        },
                      ),
                      if (_loading)
                        const Center(child: CircularProgressIndicator()),
                      Positioned(
                        left: 8,
                        bottom: 8,
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.9),
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            _mapData?.tileAttribution ?? '© OpenStreetMap contributors',
                            style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w600),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
    );
  }
}

class MissionProgressScreen extends ConsumerStatefulWidget {
  const MissionProgressScreen({super.key});

  @override
  ConsumerState<MissionProgressScreen> createState() => _MissionProgressScreenState();
}

class _MissionProgressScreenState extends ConsumerState<MissionProgressScreen> {
  final _summaryCtrl = TextEditingController(text: 'Field team update recorded from on-ground unit.');
  final _casualtiesCtrl = TextEditingController();
  bool _submitting = false;

  @override
  void dispose() {
    _summaryCtrl.dispose();
    _casualtiesCtrl.dispose();
    super.dispose();
  }

  Future<void> _submitStatus(String status) async {
    final ops = ref.read(rescueOperationsProvider);
    final mission = ops.selectedMission ?? ops.missions.firstOrNull;
    if (mission == null) return;
    setState(() => _submitting = true);
    try {
      final cas = int.tryParse(_casualtiesCtrl.text.trim());
      await ref.read(rescueOperationsProvider.notifier).transitionMissionStatus(
            missionId: mission.id,
            newStatus: status,
            summary: _summaryCtrl.text.trim().isNotEmpty
                ? _summaryCtrl.text.trim()
                : 'Transitioned mission to $status.',
            casualtiesAssisted: cas,
          );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ops = ref.watch(rescueOperationsProvider);
    final mission = ops.selectedMission ?? ops.missions.firstOrNull;

    return Scaffold(
      appBar: AppBar(title: Text(mission != null ? 'Progress · ${mission.missionCode}' : 'Mission Progress')),
      body: mission == null
          ? const Center(child: Text('No mission selected.'))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                if (ops.statusMessage != null)
                  Card(
                    color: RescueColors.operationalGreenSoft,
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text(ops.statusMessage!, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                    ),
                  ),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          'Current State: ${mission.missionStatus.toUpperCase()}',
                          style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15),
                        ),
                        const SizedBox(height: 10),
                        TextField(
                          controller: _summaryCtrl,
                          maxLines: 3,
                          decoration: const InputDecoration(
                            labelText: 'Operational Progress / Condition Notes',
                          ),
                        ),
                        const SizedBox(height: 10),
                        TextField(
                          controller: _casualtiesCtrl,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(
                            labelText: 'Casualties Assisted (optional count)',
                          ),
                        ),
                        const SizedBox(height: 14),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            for (final entry in const [
                              ('acknowledged', 'Acknowledge'),
                              ('en_route', 'En Route'),
                              ('on_scene', 'Arrived On Scene'),
                              ('in_progress', 'In Progress'),
                              ('completed', 'Complete Mission'),
                            ])
                              FilledButton.tonal(
                                onPressed: _submitting ? null : () => _submitStatus(entry.$1),
                                child: Text(entry.$2),
                              ),
                            FilledButton(
                              style: FilledButton.styleFrom(backgroundColor: RescueColors.emergencyRed),
                              onPressed: _submitting ? null : () => _submitStatus('unable_to_respond'),
                              child: const Text('Unable to Respond'),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                if (ops.pendingActions.isNotEmpty) ...[
                  Text(
                    'Pending Offline Queue (${ops.pendingActions.length}) — NOT YET ACKNOWLEDGED BY BACKEND',
                    style: const TextStyle(fontWeight: FontWeight.w800, color: RescueColors.moderateAmber, fontSize: 12),
                  ),
                  const SizedBox(height: 6),
                  for (final act in ops.pendingActions)
                    Card(
                      color: RescueColors.moderateAmberSoft,
                      child: ListTile(
                        title: Text('${act.actionType.toUpperCase()} · ${act.syncStatus}'),
                        subtitle: Text('${act.payloadJson}\nQueued: ${act.createdAt}', style: const TextStyle(fontSize: 11)),
                      ),
                    ),
                ],
                const SizedBox(height: 12),
                Text(
                  'Verified Backend Progress Log (${mission.updates.length})',
                  style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14),
                ),
                const SizedBox(height: 6),
                for (final u in mission.updates)
                  Card(
                    margin: const EdgeInsets.only(bottom: 8),
                    child: ListTile(
                      leading: const Icon(Icons.verified, color: RescueColors.operationalGreen),
                      title: Text('${u.statusFrom ?? "start"} → ${u.statusTo}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                      subtitle: Text('${u.summary}\n${u.recordedAt}', style: const TextStyle(fontSize: 12)),
                    ),
                  ),
              ],
            ),
    );
  }
}

class ResourceRequestScreen extends ConsumerStatefulWidget {
  const ResourceRequestScreen({super.key});

  @override
  ConsumerState<ResourceRequestScreen> createState() => _ResourceRequestScreenState();
}

class _ResourceRequestScreenState extends ConsumerState<ResourceRequestScreen> {
  String _capability = 'fire_suppression';
  final _qtyCtrl = TextEditingController(text: '1');
  final _noteCtrl = TextEditingController(text: 'Field team requesting immediate additional unit reinforcement.');
  bool _sending = false;
  String? _feedback;

  @override
  void dispose() {
    _qtyCtrl.dispose();
    _noteCtrl.dispose();
    super.dispose();
  }

  Future<void> _submitBackup() async {
    final ops = ref.read(rescueOperationsProvider);
    final mission = ops.selectedMission ?? ops.missions.firstOrNull;
    final auth = ref.read(rescueAuthProvider).authContext;
    if (mission == null || auth?.departmentId == null) return;
    setState(() {
      _sending = true;
      _feedback = null;
    });
    try {
      await ref.read(rescueApiClientProvider).createBackupResourceRequest(
            incidentId: mission.incidentId,
            targetDepartmentId: mission.departmentId,
            capabilityCode: _capability,
            quantity: int.tryParse(_qtyCtrl.text.trim()) ?? 1,
            justification: _noteCtrl.text.trim(),
          );
      setState(() => _feedback = 'Backup resource request submitted to command workspace.');
    } catch (e) {
      setState(() => _feedback = 'Request error: $e');
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ops = ref.watch(rescueOperationsProvider);
    final mission = ops.selectedMission ?? ops.missions.firstOrNull;
    return Scaffold(
      appBar: AppBar(title: const Text('Request Additional Support')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (mission == null)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('Select an active mission first before submitting a backup resource request.'),
              ),
            )
          else
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      'Incident: ${mission.incidentCode ?? mission.incidentId}',
                      style: const TextStyle(fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      initialValue: _capability,
                      decoration: const InputDecoration(labelText: 'Required Capability'),
                      items: const [
                        DropdownMenuItem(value: 'fire_suppression', child: Text('Fire Suppression')),
                        DropdownMenuItem(value: 'ambulance_als', child: Text('ALS Ambulance')),
                        DropdownMenuItem(value: 'traffic_perimeter', child: Text('Police Traffic Perimeter')),
                        DropdownMenuItem(value: 'heavy_road_recovery', child: Text('Heavy Road Recovery')),
                        DropdownMenuItem(value: 'feeder_isolation_crew', child: Text('APEPDCL Electrical Crew')),
                        DropdownMenuItem(value: 'structural_extrication', child: Text('Structural Extrication')),
                      ],
                      onChanged: (v) => setState(() => _capability = v ?? _capability),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _qtyCtrl,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(labelText: 'Required Quantity'),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _noteCtrl,
                      maxLines: 3,
                      decoration: const InputDecoration(labelText: 'Operational Justification'),
                    ),
                    const SizedBox(height: 14),
                    FilledButton(
                      onPressed: _sending ? null : _submitBackup,
                      child: Text(_sending ? 'Submitting...' : 'Send Assistance Request'),
                    ),
                    if (_feedback != null) ...[
                      const SizedBox(height: 10),
                      Text(_feedback!, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                    ],
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class DeptCommunicationScreen extends ConsumerStatefulWidget {
  const DeptCommunicationScreen({super.key});

  @override
  ConsumerState<DeptCommunicationScreen> createState() => _DeptCommunicationScreenState();
}

class _DeptCommunicationScreenState extends ConsumerState<DeptCommunicationScreen> {
  String? _channelId;
  List<RescueChannelItem> _channels = const [];
  List<RescueMessageItem> _messages = const [];
  final _msgCtrl = TextEditingController();
  final _scrollCtrl = ScrollController();
  bool _loading = false;
  bool _sending = false;
  String? _errorMessage;
  Timer? _pollTimer;
  RealtimeChannel? _rtChannel;

  @override
  void initState() {
    super.initState();
    _channels = ref.read(rescueOperationsProvider).channels;
    Future.microtask(_bootstrapChannel);
    _pollTimer = Timer.periodic(const Duration(seconds: 5), (_) {
      if (_channelId != null) {
        unawaited(_loadMessages(silent: true));
      }
    });
    _subscribeRealtime();
  }

  void _subscribeRealtime() {
    final sb = SupabaseBootstrap.clientOrNull;
    if (sb == null) return;
    _rtChannel = sb
        .channel('rescue-comms-${DateTime.now().millisecondsSinceEpoch}')
        .onPostgresChanges(
          event: PostgresChangeEvent.insert,
          schema: 'public',
          table: 'messages',
          callback: (payload) {
            final cid = payload.newRecord['channel_id']?.toString();
            if (mounted && cid != null && cid == _channelId) {
              unawaited(_loadMessages(markRead: true, silent: true));
            }
          },
        )
        .subscribe();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    final rt = _rtChannel;
    if (rt != null) {
      unawaited(SupabaseBootstrap.clientOrNull?.removeChannel(rt) ?? Future<void>.value());
    }
    _scrollCtrl.dispose();
    _msgCtrl.dispose();
    super.dispose();
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && _scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _bootstrapChannel() async {
    final ops = ref.read(rescueOperationsProvider);
    final api = ref.read(rescueApiClientProvider);
    final mission = ops.selectedMission ?? ops.missions.firstOrNull;
    if (mounted) {
      setState(() {
        _loading = true;
        _errorMessage = null;
      });
    }

    try {
      final ensured = <RescueChannelItem>[];
      RescueChannelItem? deptCh;
      RescueChannelItem? tacticalCh;

      try {
        deptCh = await api.ensureDepartmentChannel();
        if (deptCh.id.isNotEmpty) ensured.add(deptCh);
      } on AppApiException catch (e) {
        if (mounted) _errorMessage = '${e.message} (${e.code})';
      }

      if (mission != null) {
        try {
          tacticalCh = await api.ensureTacticalChannel(
            missionId: mission.id,
            incidentId: mission.incidentId,
            name: 'Tactical · ${mission.missionCode}',
          );
          if (tacticalCh.id.isNotEmpty) ensured.add(tacticalCh);
        } on AppApiException catch (e) {
          _errorMessage ??= '${e.message} (${e.code})';
        }
      }

      List<RescueChannelItem> fetched = const [];
      try {
        fetched = await api.fetchChannels();
      } on AppApiException catch (e) {
        _errorMessage ??= '${e.message} (${e.code})';
      }

      final byId = <String, RescueChannelItem>{};
      for (final ch in [...fetched, ...ensured, ...ops.channels]) {
        if (ch.id.isNotEmpty) {
          byId.putIfAbsent(ch.id, () => ch);
        }
      }
      final merged = byId.values.toList(growable: false);

      final String? nextChannelId = (_channelId != null && byId.containsKey(_channelId))
          ? _channelId
          : (tacticalCh?.id.isNotEmpty == true
              ? tacticalCh!.id
              : (deptCh?.id.isNotEmpty == true ? deptCh!.id : merged.firstOrNull?.id));

      if (mounted) {
        setState(() {
          _channels = merged;
          _channelId = nextChannelId;
          if (nextChannelId != null && merged.isNotEmpty) {
            _errorMessage = null;
          }
        });
      }
      if (merged.isNotEmpty) {
        ref.read(rescueOperationsProvider.notifier).setChannels(merged);
      }

      if (nextChannelId != null) {
        await _loadMessages(markRead: true);
      } else if (mounted && _errorMessage == null) {
        setState(() {
          _errorMessage = 'No department dispatch or tactical channel could be opened for this account.';
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => _errorMessage = e.toString());
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _loadMessages({bool markRead = false, bool silent = false}) async {
    final cid = _channelId;
    if (cid == null) return;
    final api = ref.read(rescueApiClientProvider);
    try {
      final msgs = await api.fetchChannelMessages(cid);
      final prevLen = _messages.length;
      if (mounted) {
        setState(() {
          _messages = msgs;
          if (!silent) _errorMessage = null;
        });
      }
      if (msgs.length > prevLen) {
        _scrollToBottom();
      }
      if (markRead) {
        await api.markChannelRead(cid);
      }
    } on AppApiException catch (e) {
      if (!silent && mounted) {
        setState(() => _errorMessage = '${e.message} (${e.code})');
      }
    } catch (e) {
      if (!silent && mounted) {
        setState(() => _errorMessage = 'Failed to load messages: $e');
      }
    }
  }

  Future<void> _send() async {
    final body = _msgCtrl.text.trim();
    if (body.isEmpty || _sending) return;
    if (_channelId == null) {
      await _bootstrapChannel();
    }
    final cid = _channelId;
    if (cid == null) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('No active communication channel available yet.')),
        );
      }
      return;
    }

    setState(() {
      _sending = true;
      _errorMessage = null;
    });
    try {
      await ref.read(rescueApiClientProvider).sendChannelMessage(cid, body: body);
      _msgCtrl.clear();
      await _loadMessages(markRead: true);
    } on AppApiException catch (e) {
      if (mounted) {
        setState(() => _errorMessage = '${e.message} (${e.code})');
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Send failed: ${e.message}')),
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() => _errorMessage = 'Failed to send message: $e');
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Send failed: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final providerChannels = ref.watch(rescueOperationsProvider).channels;
    final channels = _channels.isNotEmpty ? _channels : providerChannels;
    final activeChannel = channels.where((c) => c.id == _channelId).firstOrNull;

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Department & Mission Comms', style: TextStyle(fontSize: 16)),
            if (activeChannel != null)
              Text(
                '${activeChannel.name} · ${activeChannel.channelType.replaceAll('_', ' ')}',
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w400),
              ),
          ],
        ),
        actions: [
          IconButton(
            onPressed: _bootstrapChannel,
            tooltip: 'Sync channels and messages',
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          if (channels.isNotEmpty)
            SizedBox(
              height: 50,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                children: channels
                    .map(
                      (c) => Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: ChoiceChip(
                          label: Text(
                            c.unreadCount > 0 ? '${c.name} (${c.unreadCount})' : c.name,
                            style: const TextStyle(fontSize: 11),
                          ),
                          selected: _channelId == c.id,
                          onSelected: (_) {
                            setState(() {
                              _channelId = c.id;
                              _messages = const [];
                              _errorMessage = null;
                            });
                            unawaited(_loadMessages(markRead: true));
                          },
                        ),
                      ),
                    )
                    .toList(),
              ),
            ),
          if (_errorMessage != null)
            Container(
              width: double.infinity,
              margin: const EdgeInsets.fromLTRB(12, 6, 12, 0),
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                color: Colors.red.shade50,
                border: Border.all(color: Colors.red.shade200),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Row(
                children: [
                  Icon(Icons.error_outline, size: 18, color: Colors.red.shade700),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      _errorMessage!,
                      style: TextStyle(color: Colors.red.shade800, fontSize: 12),
                    ),
                  ),
                  TextButton(
                    onPressed: _bootstrapChannel,
                    child: const Text('Retry'),
                  ),
                ],
              ),
            ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _messages.isEmpty
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: Text(
                            activeChannel != null
                                ? 'No messages yet in ${activeChannel.name}.\nSend a message below to reach department dispatch.'
                                : 'Tap Retry to connect to your department dispatch channel.',
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: RescueColors.slate500, fontSize: 13),
                          ),
                        ),
                      )
                    : ListView.builder(
                        controller: _scrollCtrl,
                        padding: const EdgeInsets.all(12),
                        itemCount: _messages.length,
                        itemBuilder: (_, idx) {
                          final m = _messages[idx];
                          final deptSuffix = m.senderDepartmentCode != null
                              ? ' (${m.senderDepartmentCode!.toUpperCase()})'
                              : '';
                          return Card(
                            margin: const EdgeInsets.only(bottom: 8),
                            child: ListTile(
                              title: Text(
                                '${m.senderName ?? "Command"}$deptSuffix',
                                style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12),
                              ),
                              subtitle: Text(
                                '${m.body}\n${m.sentAt}',
                                style: const TextStyle(fontSize: 12),
                              ),
                            ),
                          );
                        },
                      ),
          ),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(10),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _msgCtrl,
                      enabled: !_sending,
                      textInputAction: TextInputAction.send,
                      onSubmitted: (_) => unawaited(_send()),
                      decoration: const InputDecoration(
                        hintText: 'Message department dispatch...',
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  FilledButton(
                    onPressed: _sending ? null : () => unawaited(_send()),
                    child: _sending
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                          )
                        : const Icon(Icons.send),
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

class RescueNotificationsScreen extends ConsumerWidget {
  const RescueNotificationsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ops = ref.watch(rescueOperationsProvider);
    final notifier = ref.read(rescueOperationsProvider.notifier);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Dispatch & Mission Alerts'),
        actions: [
          IconButton(onPressed: notifier.refreshAll, icon: const Icon(Icons.refresh)),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: ops.notifications.isEmpty
            ? const [
                Card(
                  child: Padding(
                    padding: EdgeInsets.all(16),
                    child: Text('No mission notifications received for your unit yet.'),
                  ),
                ),
              ]
            : ops.notifications
                .map(
                  (n) => Card(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: ListTile(
                      leading: Icon(
                        Icons.notifications_active_outlined,
                        color: n.severity == 'critical'
                            ? RescueColors.emergencyRed
                            : RescueColors.operationalBlue,
                      ),
                      title: Text(n.title, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                      subtitle: Text('${n.body}\n${n.createdAt}', style: const TextStyle(fontSize: 12)),
                    ),
                  ),
                )
                .toList(),
      ),
    );
  }
}
