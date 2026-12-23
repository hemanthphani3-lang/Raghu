import 'package:dio/dio.dart';

import '../core/config/app_env.dart';
import '../models/rescue_models.dart';

typedef AccessTokenGetter = String? Function();
typedef UnauthorizedCallback = void Function();

class RescueApiClient {
  RescueApiClient({
    required AccessTokenGetter getAccessToken,
    UnauthorizedCallback? onUnauthorized,
    Dio? dioOverride,
  }) : _dio = dioOverride ??
            Dio(
              BaseOptions(
                baseUrl: AppEnv.apiBaseUrl,
                connectTimeout: const Duration(seconds: 10),
                receiveTimeout: const Duration(seconds: 15),
                headers: const {'Content-Type': 'application/json'},
              ),
            ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          final token = getAccessToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          options.headers['X-Request-ID'] = 'resc-${DateTime.now().microsecondsSinceEpoch}';
          handler.next(options);
        },
        onError: (error, handler) async {
          final extra = error.requestOptions.extra;
          final isGet = error.requestOptions.method.toUpperCase() == 'GET';
          if (error.response == null && isGet && extra['_retried'] != true) {
            error.requestOptions.extra['_retried'] = true;
            try {
              final retried = await _dio.fetch<dynamic>(error.requestOptions);
              handler.resolve(retried);
              return;
            } catch (_) {}
          }

          if (error.response?.statusCode == 401 && onUnauthorized != null) {
            onUnauthorized();
          }
          handler.next(error);
        },
      ),
    );
  }

  final Dio _dio;

  String get currentBaseUrl => _dio.options.baseUrl;

  void updateBaseUrl(String newBaseUrl) {
    final cleaned = newBaseUrl.trim().replaceAll(RegExp(r'/+$'), '');
    if (cleaned.startsWith('http://') || cleaned.startsWith('https://')) {
      _dio.options.baseUrl = cleaned;
    }
  }

  Future<AppHealthStatus> fetchRootHealth() async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/health');
      return AppHealthStatus.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescuePersonnelAuthContext> fetchAuthMe() async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/api/v1/auth/me');
      return RescuePersonnelAuthContext.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueMapContextInfo> fetchRescueMapContext() async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/api/v1/map/rescue/context');
      return RescueMapContextInfo.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<List<RescueMissionRecord>> fetchMissions({String? statusFilter}) async {
    try {
      final res = await _dio.get<List<dynamic>>(
        '/api/v1/missions',
        queryParameters: statusFilter != null && statusFilter.isNotEmpty
            ? {'status_filter': statusFilter}
            : null,
      );
      return (res.data ?? <dynamic>[])
          .whereType<Map<String, dynamic>>()
          .map(RescueMissionRecord.fromJson)
          .toList(growable: false);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueMissionRecord> fetchMissionDetail(String missionId) async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/api/v1/missions/$missionId');
      return RescueMissionRecord.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueMissionRecord> transitionMissionStatus(
    String missionId, {
    required String newStatus,
    required String summary,
    int? casualtiesAssisted,
    Map<String, dynamic>? fieldNotes,
  }) async {
    try {
      final res = await _dio.post<Map<String, dynamic>>(
        '/api/v1/missions/$missionId/status',
        data: {
          'new_status': newStatus,
          'summary': summary,
          if (casualtiesAssisted != null) 'casualties_assisted': casualtiesAssisted,
          if (fieldNotes != null) 'field_notes': fieldNotes,
        },
      );
      return RescueMissionRecord.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueTeamGpsSnapshot> sendMissionTelemetry(
    String missionId, {
    required double latitude,
    required double longitude,
    double? accuracyM,
    double? headingDeg,
    double? speedMps,
    String? recordedAt,
  }) async {
    try {
      final res = await _dio.post<Map<String, dynamic>>(
        '/api/v1/missions/$missionId/telemetry',
        data: {
          'location': {'latitude': latitude, 'longitude': longitude},
          if (accuracyM != null) 'accuracy_m': accuracyM,
          if (headingDeg != null && headingDeg >= 0 && headingDeg <= 360) 'heading_deg': headingDeg,
          if (speedMps != null && speedMps >= 0) 'speed_mps': speedMps,
          if (recordedAt != null) 'recorded_at': recordedAt,
        },
      );
      return RescueTeamGpsSnapshot.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueMissionMapData> fetchRescueMissionMap(String missionId) async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/api/v1/map/rescue/missions/$missionId');
      return RescueMissionMapData.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<List<RescueNotificationItem>> fetchNotifications() async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/api/v1/notifications');
      final raw = res.data?['items'] as List<dynamic>? ?? <dynamic>[];
      return raw
          .whereType<Map<String, dynamic>>()
          .map(RescueNotificationItem.fromJson)
          .toList(growable: false);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<List<RescueChannelItem>> fetchChannels() async {
    try {
      final res = await _dio.get<List<dynamic>>('/api/v1/coordination/channels');
      return (res.data ?? <dynamic>[])
          .whereType<Map<String, dynamic>>()
          .map(RescueChannelItem.fromJson)
          .toList(growable: false);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueChannelItem> ensureDepartmentChannel({String? name}) async {
    try {
      final res = await _dio.post<Map<String, dynamic>>(
        '/api/v1/coordination/channels/ensure',
        data: {
          'channel_type': 'department_internal',
          'name': ?name,
        },
      );
      return RescueChannelItem.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueChannelItem> ensureTacticalChannel({
    required String missionId,
    required String incidentId,
    String? name,
  }) async {
    try {
      final res = await _dio.post<Map<String, dynamic>>(
        '/api/v1/coordination/channels/ensure',
        data: {
          'channel_type': 'mission_tactical',
          'mission_id': missionId,
          'incident_id': incidentId,
          if (name != null) 'name': name,
        },
      );
      return RescueChannelItem.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<List<RescueMessageItem>> fetchChannelMessages(String channelId, {String? since}) async {
    try {
      final res = await _dio.get<List<dynamic>>(
        '/api/v1/coordination/channels/$channelId/messages',
        queryParameters: since != null ? {'since': since} : null,
      );
      return (res.data ?? <dynamic>[])
          .whereType<Map<String, dynamic>>()
          .map(RescueMessageItem.fromJson)
          .toList(growable: false);
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<RescueMessageItem> sendChannelMessage(
    String channelId, {
    required String body,
    String messageType = 'text',
  }) async {
    try {
      final res = await _dio.post<Map<String, dynamic>>(
        '/api/v1/coordination/channels/$channelId/messages',
        data: {
          'channel_id': channelId,
          'message_type': messageType,
          'body': body,
          'metadata': const <String, dynamic>{},
        },
      );
      return RescueMessageItem.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<void> markChannelRead(String channelId) async {
    try {
      await _dio.post<void>('/api/v1/coordination/channels/$channelId/read');
    } on DioException catch (_) {
      // Non-blocking read receipt sync
    }
  }

  Future<void> createBackupResourceRequest({
    required String incidentId,
    required String targetDepartmentId,
    required String capabilityCode,
    required int quantity,
    required String justification,
  }) async {
    try {
      await _dio.post<Map<String, dynamic>>(
        '/api/v1/coordination/resource-requests',
        data: {
          'incident_id': incidentId,
          'target_department_id': targetDepartmentId,
          'requested_capability_code': capabilityCode,
          'requested_quantity': quantity,
          'priority_level': 'high',
          'justification': justification,
        },
      );
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  AppApiException _mapError(DioException e) {
    final status = e.response?.statusCode;
    final data = e.response?.data;
    if (data is Map<String, dynamic> && data['error'] is Map<String, dynamic>) {
      final errMap = data['error'] as Map<String, dynamic>;
      return AppApiException(
        code: errMap['code'] as String? ?? 'API_ERROR',
        message: errMap['message'] as String? ?? 'Backend request failed.',
        statusCode: status,
        requestId: data['request_id'] as String?,
      );
    }
    if (status != null) {
      return AppApiException(
        code: status == 401 ? 'UNAUTHORIZED' : 'HTTP_$status',
        message: e.message ?? 'Server responded with status $status.',
        statusCode: status,
      );
    }
    return const AppApiException(
      code: 'NETWORK_ERROR',
      message: 'Unable to reach PRAVAH backend server.',
      isNetworkError: true,
    );
  }
}
