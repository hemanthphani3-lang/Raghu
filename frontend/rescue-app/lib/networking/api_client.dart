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
