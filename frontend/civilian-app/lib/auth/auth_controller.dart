import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../models/api_error.dart';
import '../models/auth_context.dart';
import '../networking/api_client.dart';
import '../services/secure_session_service.dart';
import '../services/supabase_service.dart';
import 'auth_state.dart';

abstract class CivilianAuthRepository {
  Future<CivilianAuthState> restoreSession();
  Future<CivilianAuthState> signInWithEmailPassword(String email, String password);
  Future<CivilianAuthState> signUpWithEmailPassword(String email, String password, String fullName);
  Future<CivilianAuthState> startRestrictedGuestSession();
  Future<void> signOut();
  String? currentAccessToken();
}

class SupabaseCivilianAuthRepository implements CivilianAuthRepository {
  SupabaseCivilianAuthRepository(this._apiClient, this._secureStorage);

  final CivilianApiClient _apiClient;
  final SecureSessionService _secureStorage;
  String? _inMemoryToken;

  @override
  String? currentAccessToken() {
    final sb = SupabaseBootstrap.clientOrNull;
    final sbToken = sb?.auth.currentSession?.accessToken;
    if (sbToken != null && sbToken.isNotEmpty) return sbToken;
    return _inMemoryToken;
  }

  @override
  Future<CivilianAuthState> restoreSession() async {
    final sb = SupabaseBootstrap.clientOrNull;
    final session = sb?.auth.currentSession;
    if (session != null && session.accessToken.isNotEmpty) {
      _inMemoryToken = session.accessToken;
      try {
        final ctx = await _apiClient.fetchAuthMe();
        return CivilianAuthState(
          mode: CivilianSessionMode.authenticated,
          userContext: ctx,
        );
      } on AppApiException catch (e) {
        if (e.isUnauthorized) {
          await signOut();
          return CivilianAuthState(
            mode: CivilianSessionMode.sessionExpired,
            errorMessage: e.message,
          );
        }
        return CivilianAuthState(
          mode: CivilianSessionMode.error,
          errorMessage: e.message,
        );
      }
    }

    try {
      final savedGuest = await _secureStorage.readGuestSession();
      if (savedGuest.token != null && savedGuest.sessionId != null) {
        final exp = DateTime.tryParse(savedGuest.expiresAt ?? '');
        if (exp != null && exp.isAfter(DateTime.now().toUtc())) {
          _inMemoryToken = savedGuest.token;
          return CivilianAuthState(
            mode: CivilianSessionMode.guestRestricted,
            guestSession: GuestSessionPayload(
              guestSessionId: savedGuest.sessionId!,
              accessToken: savedGuest.token!,
              scope: 'guest',
              authorizedCapabilities: const ['report:submit_restricted'],
              expiresAt: savedGuest.expiresAt!,
            ),
          );
        }
        await _secureStorage.clearAll();
      }
    } catch (_) {
      // Secure storage unavailable in unsupported/headless environments
    }

    return const CivilianAuthState.unauthenticated();
  }

  @override
  Future<CivilianAuthState> signInWithEmailPassword(String email, String password) async {
    final sb = SupabaseBootstrap.clientOrNull;
    if (sb == null) {
      return const CivilianAuthState.unauthenticated(
        errorMessage: 'Supabase is not configured. Supply SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY.',
      );
    }
    try {
      final res = await sb.auth.signInWithPassword(email: email, password: password);
      final token = res.session?.accessToken;
      if (token == null || token.isEmpty) {
        return const CivilianAuthState.unauthenticated(errorMessage: 'Sign-in returned no session token.');
      }
      _inMemoryToken = token;
      await _secureStorage.clearAll();
      final ctx = await _apiClient.fetchAuthMe();
      return CivilianAuthState(mode: CivilianSessionMode.authenticated, userContext: ctx);
    } on AuthException catch (e) {
      return CivilianAuthState.unauthenticated(errorMessage: e.message);
    } on AppApiException catch (e) {
      return CivilianAuthState(mode: CivilianSessionMode.error, errorMessage: e.message);
    }
  }

  @override
  Future<CivilianAuthState> signUpWithEmailPassword(String email, String password, String fullName) async {
    final sb = SupabaseBootstrap.clientOrNull;
    if (sb == null) {
      return const CivilianAuthState.unauthenticated(
        errorMessage: 'Supabase is not configured. Supply SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY.',
      );
    }
    try {
      final res = await sb.auth.signUp(
        email: email,
        password: password,
        data: {'full_name': fullName},
      );
      final token = res.session?.accessToken;
      if (token == null || token.isEmpty) {
        return const CivilianAuthState.unauthenticated(
          errorMessage: 'Account created. Verify email if required, then sign in.',
        );
      }
      _inMemoryToken = token;
      final ctx = await _apiClient.fetchAuthMe();
      return CivilianAuthState(mode: CivilianSessionMode.authenticated, userContext: ctx);
    } on AuthException catch (e) {
      return CivilianAuthState.unauthenticated(errorMessage: e.message);
    } on AppApiException catch (e) {
      return CivilianAuthState(mode: CivilianSessionMode.error, errorMessage: e.message);
    }
  }

  @override
  Future<CivilianAuthState> startRestrictedGuestSession() async {
    try {
      final guest = await _apiClient.createGuestSession();
      _inMemoryToken = guest.accessToken;
      try {
        await _secureStorage.saveGuestSession(
          token: guest.accessToken,
          sessionId: guest.guestSessionId,
          expiresAt: guest.expiresAt,
        );
      } catch (_) {}
      return CivilianAuthState(
        mode: CivilianSessionMode.guestRestricted,
        guestSession: guest,
      );
    } on AppApiException catch (e) {
      return CivilianAuthState(mode: CivilianSessionMode.error, errorMessage: e.message);
    }
  }

  @override
  Future<void> signOut() async {
    _inMemoryToken = null;
    try {
      await _secureStorage.clearAll();
    } catch (_) {}
    final sb = SupabaseBootstrap.clientOrNull;
    if (sb != null) {
      await sb.auth.signOut();
    }
  }
}

class CivilianAuthNotifier extends StateNotifier<CivilianAuthState> {
  CivilianAuthNotifier(this._repo)
      : super(const CivilianAuthState.unauthenticated()) {
    restore();
  }

  final CivilianAuthRepository _repo;

  Future<void> restore() async {
    state = await _repo.restoreSession();
  }

  Future<void> signIn(String email, String password) async {
    state = const CivilianAuthState(mode: CivilianSessionMode.authenticating);
    state = await _repo.signInWithEmailPassword(email, password);
  }

  Future<void> signUp(String email, String password, String fullName) async {
    state = const CivilianAuthState(mode: CivilianSessionMode.authenticating);
    state = await _repo.signUpWithEmailPassword(email, password, fullName);
  }

  Future<void> enterGuestSession() async {
    state = const CivilianAuthState(mode: CivilianSessionMode.authenticating);
    state = await _repo.startRestrictedGuestSession();
  }

  void handleSessionExpired() {
    _repo.signOut();
    state = const CivilianAuthState(
      mode: CivilianSessionMode.sessionExpired,
      errorMessage: 'Session expired or unauthorized. Please sign in again.',
    );
  }

  Future<void> logout() async {
    await _repo.signOut();
    state = const CivilianAuthState.unauthenticated();
  }
}
