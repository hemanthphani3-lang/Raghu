class AppApiException implements Exception {
  const AppApiException({
    required this.code,
    required this.message,
    this.statusCode,
    this.requestId,
    this.isNetworkError = false,
  });

  final String code;
  final String message;
  final int? statusCode;
  final String? requestId;
  final bool isNetworkError;

  bool get isUnauthorized => statusCode == 401;
  bool get isForbidden => statusCode == 403;

  @override
  String toString() => '[$code] $message';
}

class AppHealthStatus {
  const AppHealthStatus({
    required this.status,
    required this.service,
    required this.version,
    required this.environment,
    required this.databaseConfigured,
    required this.timestamp,
  });

  final String status;
  final String service;
  final String version;
  final String environment;
  final bool databaseConfigured;
  final String timestamp;

  factory AppHealthStatus.fromJson(Map<String, dynamic> json) {
    return AppHealthStatus(
      status: json['status'] as String? ?? 'unknown',
      service: json['service'] as String? ?? 'pravah-api',
      version: json['version'] as String? ?? '0.1.0',
      environment: json['environment'] as String? ?? 'unknown',
      databaseConfigured: json['database_configured'] as bool? ?? false,
      timestamp: json['timestamp'] as String? ?? '',
    );
  }
}

class AssignedRescueTeamInfo {
  const AssignedRescueTeamInfo({
    required this.id,
    required this.teamCode,
    required this.name,
    required this.status,
  });

  final String id;
  final String teamCode;
  final String name;
  final String status;

  factory AssignedRescueTeamInfo.fromJson(Map<String, dynamic> json) {
    return AssignedRescueTeamInfo(
      id: json['id']?.toString() ?? '',
      teamCode: json['team_code'] as String? ?? '',
      name: json['name'] as String? ?? '',
      status: json['status'] as String? ?? 'standby',
    );
  }
}

class RescuePersonnelAuthContext {
  const RescuePersonnelAuthContext({
    required this.userId,
    required this.fullName,
    required this.roleCode,
    required this.roleName,
    required this.workspaceScope,
    required this.accountStatus,
    required this.authorizedCapabilities,
    this.departmentId,
    this.departmentName,
    this.departmentCode,
    this.assignedRescueTeam,
    this.email,
    this.expiresAt,
  });

  final String userId;
  final String fullName;
  final String roleCode;
  final String roleName;
  final String workspaceScope;
  final String accountStatus;
  final List<String> authorizedCapabilities;
  final String? departmentId;
  final String? departmentName;
  final String? departmentCode;
  final AssignedRescueTeamInfo? assignedRescueTeam;
  final String? email;
  final String? expiresAt;

  bool get isAuthorizedRescueUser =>
      accountStatus == 'active' &&
      workspaceScope == 'rescue' &&
      roleCode == 'rescue_personnel' &&
      departmentId != null &&
      departmentId!.isNotEmpty &&
      departmentName != null &&
      departmentName!.isNotEmpty;

  factory RescuePersonnelAuthContext.fromJson(Map<String, dynamic> json) {
    final role = json['role'] as Map<String, dynamic>? ?? <String, dynamic>{};
    final profile = json['profile'] as Map<String, dynamic>? ?? <String, dynamic>{};
    final dept = profile['department'] as Map<String, dynamic>?;
    final rawTeam = json['assigned_rescue_team'] as Map<String, dynamic>?;
    final rawCaps = json['authorized_capabilities'] as List<dynamic>? ?? <dynamic>[];

    return RescuePersonnelAuthContext(
      userId: json['user_id']?.toString() ?? '',
      fullName: json['full_name'] as String? ?? 'Rescue Responder',
      roleCode: role['code'] as String? ?? '',
      roleName: role['name'] as String? ?? 'Unknown',
      workspaceScope: json['workspace_scope'] as String? ?? '',
      accountStatus: json['account_status'] as String? ?? 'inactive',
      authorizedCapabilities: rawCaps.map((e) => e.toString()).toList(growable: false),
      departmentId: json['department_id']?.toString(),
      departmentName: json['department_name'] as String?,
      departmentCode: dept?['code'] as String?,
      assignedRescueTeam: rawTeam != null ? AssignedRescueTeamInfo.fromJson(rawTeam) : null,
      email: profile['email'] as String?,
      expiresAt: json['expires_at'] as String?,
    );
  }
}

class RescueMapContextInfo {
  const RescueMapContextInfo({
    required this.mapEngine,
    required this.authorizedDepartmentName,
    required this.permittedLayers,
    required this.missionRestrictedOnly,
    required this.citywideBrowsingPermitted,
  });

  final String mapEngine;
  final String authorizedDepartmentName;
  final List<String> permittedLayers;
  final bool missionRestrictedOnly;
  final bool citywideBrowsingPermitted;

  factory RescueMapContextInfo.fromJson(Map<String, dynamic> json) {
    final layers = json['permitted_layers'] as List<dynamic>? ?? <dynamic>[];
    return RescueMapContextInfo(
      mapEngine: json['map_engine'] as String? ?? 'maplibre',
      authorizedDepartmentName: json['authorized_department_name'] as String? ?? '',
      permittedLayers: layers.map((e) => e.toString()).toList(growable: false),
      missionRestrictedOnly: json['mission_restricted_only'] as bool? ?? true,
      citywideBrowsingPermitted: json['citywide_browsing_permitted'] as bool? ?? false,
    );
  }
}

class MissionLatLng {
  const MissionLatLng({required this.latitude, required this.longitude});

  final double latitude;
  final double longitude;

  factory MissionLatLng.fromJson(Map<String, dynamic> json) {
    return MissionLatLng(
      latitude: (json['latitude'] as num?)?.toDouble() ?? 17.7215,
      longitude: (json['longitude'] as num?)?.toDouble() ?? 83.2850,
    );
  }
}

class RescueTeamGpsSnapshot {
  const RescueTeamGpsSnapshot({
    this.rescueTeamId,
    this.teamCode,
    this.teamName,
    this.missionId,
    required this.latitude,
    required this.longitude,
    this.accuracyM,
    required this.recordedAt,
    this.ageSeconds = 0,
    this.isStale = false,
  });

  final String? rescueTeamId;
  final String? teamCode;
  final String? teamName;
  final String? missionId;
  final double latitude;
  final double longitude;
  final double? accuracyM;
  final String recordedAt;
  final int ageSeconds;
  final bool isStale;

  factory RescueTeamGpsSnapshot.fromJson(Map<String, dynamic> json) {
    final loc = json['location'] as Map<String, dynamic>? ?? <String, dynamic>{};
    return RescueTeamGpsSnapshot(
      rescueTeamId: json['rescue_team_id']?.toString(),
      teamCode: json['team_code']?.toString(),
      teamName: json['team_name']?.toString(),
      missionId: json['mission_id']?.toString(),
      latitude: (loc['latitude'] as num?)?.toDouble() ?? 17.7215,
      longitude: (loc['longitude'] as num?)?.toDouble() ?? 83.2850,
      accuracyM: (json['accuracy_m'] as num?)?.toDouble(),
      recordedAt: json['recorded_at']?.toString() ?? '',
      ageSeconds: (json['age_seconds'] as num?)?.toInt() ?? 0,
      isStale: json['is_stale'] == true,
    );
  }
}

class MissionUpdateEntry {
  const MissionUpdateEntry({
    required this.id,
    required this.missionId,
    this.statusFrom,
    required this.statusTo,
    required this.summary,
    this.casualtiesAssisted,
    required this.recordedAt,
  });

  final String id;
  final String missionId;
  final String? statusFrom;
  final String statusTo;
  final String summary;
  final int? casualtiesAssisted;
  final String recordedAt;

  factory MissionUpdateEntry.fromJson(Map<String, dynamic> json) {
    return MissionUpdateEntry(
      id: json['id']?.toString() ?? '',
      missionId: json['mission_id']?.toString() ?? '',
      statusFrom: json['status_from']?.toString(),
      statusTo: json['status_to']?.toString() ?? 'assigned',
      summary: json['summary']?.toString() ?? '',
      casualtiesAssisted: (json['casualties_assisted'] as num?)?.toInt(),
      recordedAt: json['recorded_at']?.toString() ?? '',
    );
  }
}

class RescueMissionRecord {
  const RescueMissionRecord({
    required this.id,
    required this.missionCode,
    required this.incidentId,
    this.incidentCode,
    this.incidentTitle,
    this.incidentSummary,
    this.hazardType,
    this.severityLevel,
    this.urgencyScore,
    required this.departmentId,
    this.departmentCode,
    this.departmentName,
    this.rescueTeamId,
    this.rescueTeamCode,
    this.rescueTeamName,
    this.resourceId,
    this.resourceCode,
    this.resourceName,
    required this.missionStatus,
    required this.priorityLevel,
    required this.targetLocation,
    this.instructions,
    this.estimatedDistanceM,
    this.estimatedDurationS,
    this.routeSource,
    this.routeCoordinates = const [],
    this.completionVerifiedAt,
    this.latestTeamLocation,
    this.updates = const [],
  });

  final String id;
  final String missionCode;
  final String incidentId;
  final String? incidentCode;
  final String? incidentTitle;
  final String? incidentSummary;
  final String? hazardType;
  final String? severityLevel;
  final double? urgencyScore;
  final String departmentId;
  final String? departmentCode;
  final String? departmentName;
  final String? rescueTeamId;
  final String? rescueTeamCode;
  final String? rescueTeamName;
  final String? resourceId;
  final String? resourceCode;
  final String? resourceName;
  final String missionStatus;
  final String priorityLevel;
  final MissionLatLng targetLocation;
  final String? instructions;
  final double? estimatedDistanceM;
  final int? estimatedDurationS;
  final String? routeSource;
  final List<MissionLatLng> routeCoordinates;
  final String? completionVerifiedAt;
  final RescueTeamGpsSnapshot? latestTeamLocation;
  final List<MissionUpdateEntry> updates;

  bool get isActiveForTracking => const {
        'assigned',
        'acknowledged',
        'en_route',
        'on_scene',
        'in_progress',
      }.contains(missionStatus);

  factory RescueMissionRecord.fromJson(Map<String, dynamic> json) {
    final target = MissionLatLng.fromJson(
      json['target_location'] as Map<String, dynamic>? ?? <String, dynamic>{},
    );
    final geom = json['route_geometry'] as Map<String, dynamic>?;
    final rawCoords = geom?['coordinates'] as List<dynamic>? ?? <dynamic>[];
    final routePts = <MissionLatLng>[];
    for (final pt in rawCoords) {
      if (pt is List && pt.length >= 2) {
        routePts.add(
          MissionLatLng(
            latitude: (pt[1] as num).toDouble(),
            longitude: (pt[0] as num).toDouble(),
          ),
        );
      }
    }
    final rawUpdates = json['updates'] as List<dynamic>? ?? <dynamic>[];
    final rawGps = json['latest_team_location'] as Map<String, dynamic>?;

    return RescueMissionRecord(
      id: json['id']?.toString() ?? '',
      missionCode: json['mission_code']?.toString() ?? '',
      incidentId: json['incident_id']?.toString() ?? '',
      incidentCode: json['incident_code']?.toString(),
      incidentTitle: json['incident_title']?.toString(),
      incidentSummary: json['incident_summary']?.toString(),
      hazardType: json['hazard_type']?.toString(),
      severityLevel: json['severity_level']?.toString(),
      urgencyScore: (json['urgency_score'] as num?)?.toDouble(),
      departmentId: json['department_id']?.toString() ?? '',
      departmentCode: json['department_code']?.toString(),
      departmentName: json['department_name']?.toString(),
      rescueTeamId: json['rescue_team_id']?.toString(),
      rescueTeamCode: json['rescue_team_code']?.toString(),
      rescueTeamName: json['rescue_team_name']?.toString(),
      resourceId: json['resource_id']?.toString(),
      resourceCode: json['resource_code']?.toString(),
      resourceName: json['resource_name']?.toString(),
      missionStatus: json['mission_status']?.toString() ?? 'assigned',
      priorityLevel: json['priority_level']?.toString() ?? 'normal',
      targetLocation: target,
      instructions: json['instructions']?.toString(),
      estimatedDistanceM: (json['estimated_distance_m'] as num?)?.toDouble(),
      estimatedDurationS: (json['estimated_duration_s'] as num?)?.toInt(),
      routeSource: json['route_source']?.toString(),
      routeCoordinates: routePts,
      completionVerifiedAt: json['completion_verified_at']?.toString(),
      latestTeamLocation: rawGps != null ? RescueTeamGpsSnapshot.fromJson(rawGps) : null,
      updates: rawUpdates
          .whereType<Map<String, dynamic>>()
          .map(MissionUpdateEntry.fromJson)
          .toList(growable: false),
    );
  }
}

class RescueMissionMapData {
  const RescueMissionMapData({
    required this.tileAttribution,
    required this.mission,
    this.ownTeamLocation,
  });

  final String tileAttribution;
  final RescueMissionRecord mission;
  final RescueTeamGpsSnapshot? ownTeamLocation;

  factory RescueMissionMapData.fromJson(Map<String, dynamic> json) {
    final ownRaw = json['own_team_location'] as Map<String, dynamic>?;
    return RescueMissionMapData(
      tileAttribution: json['tile_attribution']?.toString() ?? '© OpenStreetMap contributors',
      mission: RescueMissionRecord.fromJson(
        json['mission'] as Map<String, dynamic>? ?? <String, dynamic>{},
      ),
      ownTeamLocation: ownRaw != null ? RescueTeamGpsSnapshot.fromJson(ownRaw) : null,
    );
  }
}

class RescueChannelItem {
  const RescueChannelItem({
    required this.id,
    required this.channelCode,
    required this.name,
    required this.channelType,
    this.incidentId,
    this.missionId,
    this.unreadCount = 0,
    this.lastMessagePreview,
  });

  final String id;
  final String channelCode;
  final String name;
  final String channelType;
  final String? incidentId;
  final String? missionId;
  final int unreadCount;
  final String? lastMessagePreview;

  factory RescueChannelItem.fromJson(Map<String, dynamic> json) {
    return RescueChannelItem(
      id: json['id']?.toString() ?? '',
      channelCode: json['channel_code']?.toString() ?? '',
      name: json['name']?.toString() ?? 'Coordination Room',
      channelType: json['channel_type']?.toString() ?? 'interdepartmental',
      incidentId: json['incident_id']?.toString(),
      missionId: json['mission_id']?.toString(),
      unreadCount: (json['unread_count'] as num?)?.toInt() ?? 0,
      lastMessagePreview: json['last_message_preview']?.toString(),
    );
  }
}

class RescueMessageItem {
  const RescueMessageItem({
    required this.id,
    required this.channelId,
    this.senderName,
    this.senderDepartmentCode,
    required this.messageType,
    required this.body,
    required this.sentAt,
  });

  final String id;
  final String channelId;
  final String? senderName;
  final String? senderDepartmentCode;
  final String messageType;
  final String body;
  final String sentAt;

  factory RescueMessageItem.fromJson(Map<String, dynamic> json) {
    return RescueMessageItem(
      id: json['id']?.toString() ?? '',
      channelId: json['channel_id']?.toString() ?? '',
      senderName: json['sender_name']?.toString(),
      senderDepartmentCode: json['sender_department_code']?.toString(),
      messageType: json['message_type']?.toString() ?? 'text',
      body: json['body']?.toString() ?? '',
      sentAt: json['sent_at']?.toString() ?? '',
    );
  }
}

class RescueNotificationItem {
  const RescueNotificationItem({
    required this.id,
    required this.title,
    required this.body,
    required this.severity,
    required this.isRead,
    required this.createdAt,
  });

  final String id;
  final String title;
  final String body;
  final String severity;
  final bool isRead;
  final String createdAt;

  factory RescueNotificationItem.fromJson(Map<String, dynamic> json) {
    return RescueNotificationItem(
      id: json['id']?.toString() ?? '',
      title: json['title']?.toString() ?? 'Notification',
      body: json['body']?.toString() ?? '',
      severity: json['severity']?.toString() ?? 'info',
      isRead: json['is_read'] == true,
      createdAt: json['created_at']?.toString() ?? '',
    );
  }
}

class PendingOfflineMissionAction {
  const PendingOfflineMissionAction({
    this.localId,
    required this.actionType,
    required this.missionId,
    required this.payloadJson,
    required this.createdAt,
    required this.syncStatus,
    this.lastError,
  });

  final int? localId;
  final String actionType; // 'status_update' | 'telemetry' | 'message'
  final String missionId;
  final String payloadJson;
  final String createdAt;
  final String syncStatus; // 'pending' | 'failed'
  final String? lastError;

  factory PendingOfflineMissionAction.fromDbMap(Map<String, dynamic> m) {
    return PendingOfflineMissionAction(
      localId: (m['local_id'] as num?)?.toInt(),
      actionType: m['action_type']?.toString() ?? 'status_update',
      missionId: m['mission_id']?.toString() ?? '',
      payloadJson: m['payload_json']?.toString() ?? '{}',
      createdAt: m['created_at']?.toString() ?? '',
      syncStatus: m['sync_status']?.toString() ?? 'pending',
      lastError: m['last_error']?.toString(),
    );
  }
}
