import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../core/config/app_env.dart';
import '../models/api_error.dart';
import '../models/auth_context.dart';
import '../models/report_draft.dart';

typedef AccessTokenGetter = String? Function();
typedef UnauthorizedCallback = void Function();

class ReportSubmissionOutcome {
  const ReportSubmissionOutcome({
    required this.report,
    this.incidentId,
    this.incidentCode,
    this.clusteringDecision,
    required this.processingStatus,
    this.requiresLocationAssistance = false,
    this.locationUnavailable = false,
    this.duplicateSubmission = false,
  });

  final SubmittedReportRecord report;
  final String? incidentId;
  final String? incidentCode;
  final String? clusteringDecision;
  final String processingStatus;
  final bool requiresLocationAssistance;
  final bool locationUnavailable;
  final bool duplicateSubmission;

  factory ReportSubmissionOutcome.fromJson(Map<String, dynamic> json) {
    final reportMap = (json['report'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    final incidentMap = json['incident'] as Map<String, dynamic>?;
    final geoMap = (json['geospatial'] as Map<String, dynamic>?) ?? <String, dynamic>{};
    return ReportSubmissionOutcome(
      report: SubmittedReportRecord.fromJson(reportMap),
      incidentId: incidentMap?['id']?.toString() ?? reportMap['linked_incident_id']?.toString(),
      incidentCode: incidentMap?['incident_code']?.toString(),
      clusteringDecision: json['clustering_decision']?.toString(),
      processingStatus: json['processing_status']?.toString() ??
          reportMap['ingestion_status']?.toString() ??
          'received',
      requiresLocationAssistance: geoMap['requires_location_assistance'] == true,
      locationUnavailable: geoMap['location_unavailable'] == true,
      duplicateSubmission: reportMap['duplicate_submission'] == true ||
          json['clustering_decision']?.toString() == 'duplicate_client_submission_returned',
    );
  }
}

class CivilianApiClient {
  CivilianApiClient({
    required AccessTokenGetter getAccessToken,
    UnauthorizedCallback? onUnauthorized,
    Dio? dioOverride,
  }) : _dio = dioOverride ??
            Dio(
              BaseOptions(
                baseUrl: AppEnv.apiBaseUrl,
                connectTimeout: const Duration(seconds: 10),
                receiveTimeout: const Duration(seconds: 25),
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
          options.headers['X-Request-ID'] = 'civ-${DateTime.now().microsecondsSinceEpoch}';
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
            } catch (_) {
              // Fall through to normalized error mapping
            }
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

  Future<AuthUserContext> fetchAuthMe() async {
    try {
      final res = await _dio.get<Map<String, dynamic>>('/api/v1/auth/me');
      return AuthUserContext.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<GuestSessionPayload> createGuestSession() async {
    try {
      final res = await _dio.post<Map<String, dynamic>>('/api/v1/auth/guest-session');
      return GuestSessionPayload.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<ReportSubmissionOutcome> submitQueuedReport(QueuedOfflineReport item) async {
    final payloadMap = <String, dynamic>{
      'client_submission_id': item.clientSubmissionId,
      'is_sos': item.isSos,
      if (item.categoryApiValue != null) 'incident_category': item.categoryApiValue,
      if (item.description != null && item.description!.trim().isNotEmpty)
        'raw_description': item.description!.trim(),
      if (item.latitude != null && item.longitude != null && !item.locationUnavailable)
        'location': {
          'latitude': item.latitude,
          'longitude': item.longitude,
        },
      if (item.locationAccuracyM != null) 'location_accuracy_m': item.locationAccuracyM,
      if (item.locationCapturedAt != null) 'location_captured_at': item.locationCapturedAt,
      'location_source': item.locationSource,
      'is_last_known_location': item.isLastKnownLocation,
      'location_unavailable': item.locationUnavailable,
      'requires_location_assistance': item.requiresLocationAssistance,
      if (item.locationUncertaintyNote != null)
        'location_uncertainty_note': item.locationUncertaintyNote,
      'reported_at': item.reportedAt,
    };

    try {
      if (item.photoBase64 != null && item.photoBase64!.isNotEmpty) {
        final Uint8List bytes = base64Decode(item.photoBase64!);
        final mimeParts = (item.photoMimeType ?? 'image/jpeg').split('/');
        final formData = FormData.fromMap({
          'payload_json': jsonEncode(payloadMap),
          'image': MultipartFile.fromBytes(
            bytes,
            filename: item.photoName ?? 'hazard.jpg',
            contentType: DioMediaType(
              mimeParts.isNotEmpty ? mimeParts[0] : 'image',
              mimeParts.length > 1 ? mimeParts[1] : 'jpeg',
            ),
          ),
        });
        final res = await _dio.post<Map<String, dynamic>>(
          '/api/v1/reports',
          data: formData,
          options: Options(contentType: 'multipart/form-data'),
        );
        return ReportSubmissionOutcome.fromJson(res.data ?? <String, dynamic>{});
      }

      final res = await _dio.post<Map<String, dynamic>>(
        '/api/v1/reports',
        data: payloadMap,
      );
      return ReportSubmissionOutcome.fromJson(res.data ?? <String, dynamic>{});
    } on DioException catch (e) {
      throw _mapError(e);
    }
  }

  Future<List<SubmittedReportRecord>> fetchMyReports() async {
    try {
      final res = await _dio.get<List<dynamic>>('/api/v1/reports/mine');
      final list = res.data ?? <dynamic>[];
      return list
          .whereType<Map<String, dynamic>>()
          .map(SubmittedReportRecord.fromJson)
          .toList();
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
        message: e.message ?? 'Backend responded with status $status.',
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
