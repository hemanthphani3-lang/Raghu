import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/constants/hazard_categories.dart';
import '../../core/theme/pravah_theme.dart';
import '../../models/report_draft.dart';
import '../../state/providers.dart';

class ReportIncidentScreen extends ConsumerStatefulWidget {
  const ReportIncidentScreen({super.key});

  @override
  ConsumerState<ReportIncidentScreen> createState() => _ReportIncidentScreenState();
}

class _ReportIncidentScreenState extends ConsumerState<ReportIncidentScreen> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _descCtrl;
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    _descCtrl = TextEditingController(text: ref.read(reportDraftProvider).description);
    Future.microtask(() => ref.read(reportSyncProvider.notifier).refreshLocation());
  }

  @override
  void dispose() {
    _descCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickPhoto({required bool fromCamera}) async {
    try {
      final picked = await ref
          .read(mediaPickerServiceProvider)
          .pickSinglePhoto(fromCamera: fromCamera);
      if (picked != null) {
        ref.read(reportDraftProvider.notifier).attachPickedPhoto(picked);
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Unable to attach photo on this device: $e')),
      );
    }
  }

  Future<void> _submitReport() async {
    final draft = ref.read(reportDraftProvider);
    if (!draft.hasAnyPayload) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Select a hazard category, attach a photo, or enter a brief description (non-SOS report rule).',
          ),
        ),
      );
      return;
    }

    setState(() => _submitting = true);
    try {
      final result = await ref.read(reportSyncProvider.notifier).submitReport(
            isSos: false,
            draft: draft,
          );
      if (!mounted) return;
      setState(() => _submitting = false);

      final received = result.syncState == OfflineSyncStatus.received;
      if (received || result.syncState == OfflineSyncStatus.queued) {
        ref.read(reportDraftProvider.notifier).clear();
        _descCtrl.clear();
      }

      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          icon: Icon(
            received
                ? Icons.verified_rounded
                : (result.syncState == OfflineSyncStatus.queued
                    ? Icons.cloud_upload_outlined
                    : Icons.error_outline),
            color: received
                ? PravahColors.operationalGreen
                : (result.syncState == OfflineSyncStatus.queued
                    ? PravahColors.moderateAmber
                    : PravahColors.emergencyRed),
            size: 32,
          ),
          title: Text(
            received
                ? 'Emergency Report Submitted'
                : (result.syncState == OfflineSyncStatus.queued
                    ? 'Report Saved Offline (Queued)'
                    : 'Report Delivery Issue'),
          ),
          content: Text(
            received
                ? 'Server confirmed durable ingestion and triage.\n\n'
                    '- Report ID: ${result.backendReportId ?? result.clientSubmissionId}\n'
                    '- Incident Ref: ${result.linkedIncidentId ?? "Pending"}\n'
                    '- Processing State: ${result.backendProcessingStatus ?? "routed"}\n'
                    '- Location Status: ${result.locationUnavailable ? "Requires dispatcher assistance" : (result.isLastKnownLocation ? "Last-known GPS used" : "GPS locked")}'
                : 'No server acknowledgement yet (${result.syncState.label}). Stored safely locally with ID ${result.clientSubmissionId} for automatic retry.'
                    '${result.lastError != null ? "\n\nReason: ${result.lastError}" : ""}',
          ),
          actions: [
            FilledButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Done'),
            ),
          ],
        ),
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final draft = ref.watch(reportDraftProvider);
    final notifier = ref.read(reportDraftProvider.notifier);
    final syncState = ref.watch(reportSyncProvider);
    final loc = syncState.latestLocation;

    return Scaffold(
      appBar: AppBar(title: const Text('Report Hazard')),
      body: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Automatic GPS Acquisition Status
              Card(
                child: ListTile(
                  leading: Icon(
                    loc?.locationUnavailable == true
                        ? Icons.location_off_outlined
                        : Icons.gps_fixed_rounded,
                    color: loc?.locationUnavailable == true
                        ? PravahColors.moderateAmber
                        : PravahColors.operationalBlue,
                  ),
                  title: const Text(
                    'Automatic GPS Acquisition Status',
                    style: TextStyle(fontWeight: FontWeight.w700),
                  ),
                  subtitle: Text(
                    syncState.isLocationLoading
                        ? 'Acquiring current device GPS coordinates...'
                        : (loc?.statusLabel ?? 'Standby — acquiring GPS automatically...'),
                  ),
                  trailing: IconButton(
                    tooltip: 'Re-acquire GPS',
                    icon: const Icon(Icons.refresh),
                    onPressed: syncState.isLocationLoading
                        ? null
                        : () => ref.read(reportSyncProvider.notifier).refreshLocation(),
                  ),
                ),
              ),
              const SizedBox(height: 16),

              // 1. Optional Incident Category
              const Text(
                '1. Incident Category (Optional)',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: HazardCategory.values.map((cat) {
                  final selected = draft.category == cat;
                  return ChoiceChip(
                    label: Text(cat.displayLabel, style: const TextStyle(fontSize: 12)),
                    selected: selected,
                    onSelected: (val) => notifier.setCategory(val ? cat : null),
                  );
                }).toList(),
              ),
              const SizedBox(height: 18),

              // 2. Optional Static Photograph
              const Text(
                '2. Static Photograph (Optional)',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
              ),
              const SizedBox(height: 8),
              if (draft.hasPhoto)
                Card(
                  color: PravahColors.operationalGreenSoft,
                  child: ListTile(
                    leading: const Icon(Icons.photo_library_outlined, color: PravahColors.operationalGreen),
                    title: Text(draft.photoName ?? 'Attached Hazard Photo'),
                    subtitle: Text('${((draft.photoBytes?.length ?? 0) / 1024).toStringAsFixed(1)} KB (${draft.photoMimeType ?? "image"})'),
                    trailing: IconButton(
                      tooltip: 'Remove Photo',
                      icon: const Icon(Icons.close),
                      onPressed: () => notifier.attachPickedPhoto(null),
                    ),
                  ),
                )
              else
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => _pickPhoto(fromCamera: true),
                        icon: const Icon(Icons.camera_alt_outlined),
                        label: const Text('Take Photo'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => _pickPhoto(fromCamera: false),
                        icon: const Icon(Icons.photo_outlined),
                        label: const Text('Choose Gallery'),
                      ),
                    ),
                  ],
                ),
              const SizedBox(height: 18),

              // 3. Optional Text Description
              const Text(
                '3. Situation Description (Optional)',
                style: TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
              ),
              const SizedBox(height: 8),
              TextFormField(
                controller: _descCtrl,
                maxLines: 4,
                onChanged: notifier.setDescription,
                decoration: const InputDecoration(
                  hintText:
                      'Optional details about fire, blocked roads, transformer sparks, or trapped citizens...',
                ),
              ),
              const SizedBox(height: 22),

              FilledButton.icon(
                onPressed: _submitting ? null : _submitReport,
                icon: _submitting
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Icon(Icons.send_rounded),
                label: Text(_submitting ? 'Submitting Report...' : 'Submit Hazard Report'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
