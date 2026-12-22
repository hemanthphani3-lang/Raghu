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
