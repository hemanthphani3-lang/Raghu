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

class AuthUserContext {
  const AuthUserContext({
    required this.userId,
    required this.fullName,
    required this.roleCode,
    required this.roleName,
    required this.workspaceScope,
    required this.accountStatus,
    required this.authorizedCapabilities,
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
  final String? email;
  final String? expiresAt;

  factory AuthUserContext.fromJson(Map<String, dynamic> json) {
    final role = (json['role'] as Map<String, dynamic>? ?? <String, dynamic>{});
    final profile = (json['profile'] as Map<String, dynamic>? ?? <String, dynamic>{});
    final rawCaps = (json['authorized_capabilities'] as List<dynamic>? ?? <dynamic>[]);

    return AuthUserContext(
      userId: json['user_id']?.toString() ?? '',
      fullName: json['full_name'] as String? ?? 'PRAVAH Citizen',
      roleCode: role['code'] as String? ?? 'civilian',
      roleName: role['name'] as String? ?? 'Civilian',
      workspaceScope: json['workspace_scope'] as String? ?? 'civilian',
      accountStatus: json['account_status'] as String? ?? 'active',
      authorizedCapabilities: rawCaps.map((e) => e.toString()).toList(growable: false),
      email: profile['email'] as String?,
      expiresAt: json['expires_at'] as String?,
    );
  }
}

class GuestSessionPayload {
  const GuestSessionPayload({
    required this.guestSessionId,
    required this.accessToken,
    required this.scope,
    required this.authorizedCapabilities,
    required this.expiresAt,
  });

  final String guestSessionId;
  final String accessToken;
  final String scope;
  final List<String> authorizedCapabilities;
  final String expiresAt;

  factory GuestSessionPayload.fromJson(Map<String, dynamic> json) {
    final rawCaps = (json['authorized_capabilities'] as List<dynamic>? ?? <dynamic>[]);
    return GuestSessionPayload(
      guestSessionId: json['guest_session_id']?.toString() ?? '',
      accessToken: json['access_token'] as String? ?? '',
      scope: json['scope'] as String? ?? 'guest',
      authorizedCapabilities: rawCaps.map((e) => e.toString()).toList(growable: false),
      expiresAt: json['expires_at'] as String? ?? '',
    );
  }
}
