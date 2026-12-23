import '../core/constants/hazard_categories.dart';

enum OfflineSyncStatus {
  queued('queued', 'Queued Offline'),
  sending('sending', 'Sending...'),
  received('received', 'Received by PRAVAH'),
  failed('failed', 'Delivery Failed (Will Retry)');

  const OfflineSyncStatus(this.apiValue, this.label);
  final String apiValue;
  final String label;

  static OfflineSyncStatus fromString(String? raw) {
    for (final s in OfflineSyncStatus.values) {
      if (s.apiValue == raw) return s;
    }
    return OfflineSyncStatus.queued;
  }
}

class CapturedLocationSnapshot {
  const CapturedLocationSnapshot({
    this.latitude,
    this.longitude,
    this.accuracyMeters,
    required this.capturedAt,
    required this.source,
    this.isLastKnownLocation = false,
    this.locationUnavailable = false,
    this.requiresLocationAssistance = false,
    this.uncertaintyNote,
  });

  final double? latitude;
  final double? longitude;
  final double? accuracyMeters;
  final DateTime capturedAt;
  final String source;
  final bool isLastKnownLocation;
  final bool locationUnavailable;
  final bool requiresLocationAssistance;
  final String? uncertaintyNote;

  bool get hasCoordinates => latitude != null && longitude != null && !locationUnavailable;

  String get statusLabel {
    if (locationUnavailable || !hasCoordinates) {
      return uncertaintyNote ?? 'Location unavailable — report flagged for dispatcher assistance';
    }
    if (isLastKnownLocation) {
      final acc = accuracyMeters != null ? ' (~${accuracyMeters!.toStringAsFixed(0)}m)' : '';
      return 'Last-known GPS used$acc — uncertain location';
    }
    final acc = accuracyMeters != null ? ' (±${accuracyMeters!.toStringAsFixed(0)}m)' : '';
    return 'GPS acquired: ${latitude!.toStringAsFixed(4)}, ${longitude!.toStringAsFixed(4)}$acc';
  }
}

class CivilianReportDraft {
  const CivilianReportDraft({
    this.category,
    this.description = '',
    this.photoName,
    this.photoMimeType,
    this.photoBytes,
    this.photoLocalPath,
  });

  final HazardCategory? category;
  final String description;
  final String? photoName;
  final String? photoMimeType;
  final List<int>? photoBytes;
  final String? photoLocalPath;

  bool get hasPhoto => photoBytes != null && photoBytes!.isNotEmpty;

  bool get hasAnyPayload =>
      category != null || hasPhoto || description.trim().isNotEmpty;

  CivilianReportDraft copyWith({
    HazardCategory? category,
    bool clearCategory = false,
    String? description,
    String? photoName,
    String? photoMimeType,
    List<int>? photoBytes,
    String? photoLocalPath,
    bool clearPhoto = false,
  }) {
    return CivilianReportDraft(
      category: clearCategory ? null : (category ?? this.category),
      description: description ?? this.description,
      photoName: clearPhoto ? null : (photoName ?? this.photoName),
      photoMimeType: clearPhoto ? null : (photoMimeType ?? this.photoMimeType),
      photoBytes: clearPhoto ? null : (photoBytes ?? this.photoBytes),
      photoLocalPath: clearPhoto ? null : (photoLocalPath ?? this.photoLocalPath),
    );
  }
}

class QueuedOfflineReport {
  const QueuedOfflineReport({
    required this.clientSubmissionId,
    required this.isSos,
    this.categoryApiValue,
    this.description,
    this.photoLocalPath,
    this.photoName,
    this.photoMimeType,
    this.photoBase64,
    this.latitude,
    this.longitude,
    this.locationAccuracyM,
    this.locationCapturedAt,
    required this.locationSource,
    required this.isLastKnownLocation,
    required this.locationUnavailable,
    required this.requiresLocationAssistance,
    this.locationUncertaintyNote,
    required this.reportedAt,
    required this.syncState,
    this.retryCount = 0,
    this.lastError,
    this.backendReportId,
    this.linkedIncidentId,
    this.backendProcessingStatus,
  });

  final String clientSubmissionId;
  final bool isSos;
  final String? categoryApiValue;
  final String? description;
  final String? photoLocalPath;
  final String? photoName;
  final String? photoMimeType;
  final String? photoBase64;
  final double? latitude;
  final double? longitude;
  final double? locationAccuracyM;
  final String? locationCapturedAt;
  final String locationSource;
  final bool isLastKnownLocation;
  final bool locationUnavailable;
  final bool requiresLocationAssistance;
  final String? locationUncertaintyNote;
  final String reportedAt;
  final OfflineSyncStatus syncState;
  final int retryCount;
  final String? lastError;
  final String? backendReportId;
  final String? linkedIncidentId;
  final String? backendProcessingStatus;

  QueuedOfflineReport copyWith({
    OfflineSyncStatus? syncState,
    int? retryCount,
    String? lastError,
    bool clearError = false,
    String? backendReportId,
    String? linkedIncidentId,
    String? backendProcessingStatus,
  }) {
    return QueuedOfflineReport(
      clientSubmissionId: clientSubmissionId,
      isSos: isSos,
      categoryApiValue: categoryApiValue,
      description: description,
      photoLocalPath: photoLocalPath,
      photoName: photoName,
      photoMimeType: photoMimeType,
      photoBase64: photoBase64,
      latitude: latitude,
      longitude: longitude,
      locationAccuracyM: locationAccuracyM,
      locationCapturedAt: locationCapturedAt,
      locationSource: locationSource,
      isLastKnownLocation: isLastKnownLocation,
      locationUnavailable: locationUnavailable,
      requiresLocationAssistance: requiresLocationAssistance,
      locationUncertaintyNote: locationUncertaintyNote,
      reportedAt: reportedAt,
      syncState: syncState ?? this.syncState,
      retryCount: retryCount ?? this.retryCount,
      lastError: clearError ? null : (lastError ?? this.lastError),
      backendReportId: backendReportId ?? this.backendReportId,
      linkedIncidentId: linkedIncidentId ?? this.linkedIncidentId,
      backendProcessingStatus: backendProcessingStatus ?? this.backendProcessingStatus,
    );
  }

  Map<String, dynamic> toDbMap() => {
        'client_submission_id': clientSubmissionId,
        'is_sos': isSos ? 1 : 0,
        'category_api_value': categoryApiValue,
        'description': description,
        'photo_local_path': photoLocalPath,
        'photo_name': photoName,
        'photo_mime_type': photoMimeType,
        'photo_base64': photoBase64,
        'latitude': latitude,
        'longitude': longitude,
        'location_accuracy_m': locationAccuracyM,
        'location_captured_at': locationCapturedAt,
        'location_source': locationSource,
        'is_last_known_location': isLastKnownLocation ? 1 : 0,
        'location_unavailable': locationUnavailable ? 1 : 0,
        'requires_location_assistance': requiresLocationAssistance ? 1 : 0,
        'location_uncertainty_note': locationUncertaintyNote,
        'reported_at': reportedAt,
        'sync_state': syncState.apiValue,
        'retry_count': retryCount,
        'last_error': lastError,
        'backend_report_id': backendReportId,
        'linked_incident_id': linkedIncidentId,
        'backend_processing_status': backendProcessingStatus,
      };

  factory QueuedOfflineReport.fromDbMap(Map<String, dynamic> map) {
    return QueuedOfflineReport(
      clientSubmissionId: map['client_submission_id'] as String,
      isSos: (map['is_sos'] as num? ?? 0) == 1,
      categoryApiValue: map['category_api_value'] as String?,
      description: map['description'] as String?,
      photoLocalPath: map['photo_local_path'] as String?,
      photoName: map['photo_name'] as String?,
      photoMimeType: map['photo_mime_type'] as String?,
      photoBase64: map['photo_base64'] as String?,
      latitude: (map['latitude'] as num?)?.toDouble(),
      longitude: (map['longitude'] as num?)?.toDouble(),
      locationAccuracyM: (map['location_accuracy_m'] as num?)?.toDouble(),
      locationCapturedAt: map['location_captured_at'] as String?,
      locationSource: (map['location_source'] as String?) ?? 'gps',
      isLastKnownLocation: (map['is_last_known_location'] as num? ?? 0) == 1,
      locationUnavailable: (map['location_unavailable'] as num? ?? 0) == 1,
      requiresLocationAssistance: (map['requires_location_assistance'] as num? ?? 0) == 1,
      locationUncertaintyNote: map['location_uncertainty_note'] as String?,
      reportedAt: map['reported_at'] as String,
      syncState: OfflineSyncStatus.fromString(map['sync_state'] as String?),
      retryCount: (map['retry_count'] as num?)?.toInt() ?? 0,
      lastError: map['last_error'] as String?,
      backendReportId: map['backend_report_id'] as String?,
      linkedIncidentId: map['linked_incident_id'] as String?,
      backendProcessingStatus: map['backend_processing_status'] as String?,
    );
  }
}

class SubmittedReportRecord {
  const SubmittedReportRecord({
    required this.id,
    this.clientSubmissionId,
    required this.isSos,
    this.incidentCategory,
    this.rawDescription,
    required this.ingestionStatus,
    this.linkedIncidentId,
    this.linkedIncidentCode,
    this.linkedIncidentStatus,
    this.lifecycleStage = 'report_received',
    this.lifecycleLabel = 'Report received',
    this.authorizedEtaMinutes,
    this.activeMissionsCount = 0,
    this.locationUnavailable = false,
    this.requiresLocationAssistance = false,
    this.isLastKnownLocation = false,
    this.locationAccuracyM,
    required this.reportedAt,
    required this.createdAt,
  });

  final String id;
  final String? clientSubmissionId;
  final bool isSos;
  final String? incidentCategory;
  final String? rawDescription;
  final String ingestionStatus;
  final String? linkedIncidentId;
  final String? linkedIncidentCode;
  final String? linkedIncidentStatus;
  final String lifecycleStage;
  final String lifecycleLabel;
  final int? authorizedEtaMinutes;
  final int activeMissionsCount;
  final bool locationUnavailable;
  final bool requiresLocationAssistance;
  final bool isLastKnownLocation;
  final double? locationAccuracyM;
  final String reportedAt;
  final String createdAt;

  factory SubmittedReportRecord.fromJson(Map<String, dynamic> json) {
    return SubmittedReportRecord(
      id: json['id']?.toString() ?? '',
      clientSubmissionId: json['client_submission_id']?.toString(),
      isSos: json['is_sos'] == true,
      incidentCategory: json['incident_category']?.toString(),
      rawDescription: json['raw_description']?.toString(),
      ingestionStatus: json['ingestion_status']?.toString() ?? 'received',
      linkedIncidentId: json['linked_incident_id']?.toString(),
      linkedIncidentCode: json['linked_incident_code']?.toString(),
      linkedIncidentStatus: json['linked_incident_status']?.toString(),
      lifecycleStage: json['lifecycle_stage']?.toString() ?? 'report_received',
      lifecycleLabel: json['lifecycle_label']?.toString() ?? 'Report received',
      authorizedEtaMinutes: (json['authorized_eta_minutes'] as num?)?.toInt(),
      activeMissionsCount: (json['active_missions_count'] as num?)?.toInt() ?? 0,
      locationUnavailable: json['location_unavailable'] == true,
      requiresLocationAssistance: json['requires_location_assistance'] == true,
      isLastKnownLocation: json['is_last_known_location'] == true,
      locationAccuracyM: (json['location_accuracy_m'] as num?)?.toDouble(),
      reportedAt: json['reported_at']?.toString() ?? '',
      createdAt: json['created_at']?.toString() ?? '',
    );
  }
}
