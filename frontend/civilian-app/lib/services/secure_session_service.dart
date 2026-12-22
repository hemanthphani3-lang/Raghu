import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class SecureSessionService {
  SecureSessionService({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  static const String _guestTokenKey = 'pravah_guest_access_token';
  static const String _guestSessionIdKey = 'pravah_guest_session_id';
  static const String _guestExpiresAtKey = 'pravah_guest_expires_at';

  final FlutterSecureStorage _storage;

  Future<void> saveGuestSession({
    required String token,
    required String sessionId,
    required String expiresAt,
  }) async {
    await _storage.write(key: _guestTokenKey, value: token);
    await _storage.write(key: _guestSessionIdKey, value: sessionId);
    await _storage.write(key: _guestExpiresAtKey, value: expiresAt);
  }

  Future<({String? token, String? sessionId, String? expiresAt})> readGuestSession() async {
    final token = await _storage.read(key: _guestTokenKey);
    final sessionId = await _storage.read(key: _guestSessionIdKey);
    final expiresAt = await _storage.read(key: _guestExpiresAtKey);
    return (token: token, sessionId: sessionId, expiresAt: expiresAt);
  }

  Future<void> clearAll() async {
    await _storage.delete(key: _guestTokenKey);
    await _storage.delete(key: _guestSessionIdKey);
    await _storage.delete(key: _guestExpiresAtKey);
  }
}
