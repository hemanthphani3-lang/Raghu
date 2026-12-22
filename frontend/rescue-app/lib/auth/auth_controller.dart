import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../models/rescue_models.dart';
import '../networking/api_client.dart';
import '../services/rescue_services.dart';

enum RescueAuthStatus {
  unauthenticated,
  authenticating,
  authorized,
  unauthorizedRole,
  sessionExpired,
  error,
}

class RescueAuthState {
  const RescueAuthState({
    required this.status,
    this.authContext,
    this.errorMessage,
  });

  const RescueAuthState.unauthenticated({String? errorMessage})
      : this(
          status: errorMessage == null
              ? RescueAuthStatus.unauthenticated
              : RescueAuthStatus.error,
          errorMessage: errorMessage,
        );

  final RescueAuthStatus status;
  final RescuePersonnelAuthContext? authContext;
  final String? errorMessage;

  bool get isAuthorized => status == RescueAuthStatus.authorized && authContext != null;
}

abstract class RescueAuthRepository {
  Future<RescueAuthState> restoreSession();
  Future<RescueAuthState> signInWithEmailPassword(String email, String password);
  Future<void> signOut();
}

class SupabaseRescueAuthRepository implements RescueAuthRepository {
  SupabaseRescueAuthRepository(this._apiClient, this._secureStorage);

  final RescueApiClient _apiClient;
  final RescueSecureStorageService _secureStorage;

  Future<RescueAuthState> _verifyAuthorizedRescueContext() async {
    try {
      final ctx = await _apiClient.fetchAuthMe();
      if (!ctx.isAuthorizedRescueUser) {
        return RescueAuthState(
          status: RescueAuthStatus.unauthorizedRole,
          authContext: ctx,
          errorMessage:
              'Access denied: role "${ctx.roleName}" (${ctx.workspaceScope}) is not authorized rescue personnel assigned to an active department.',
        );
      }
      if (ctx.departmentId != null) {
        try {
          await _secureStorage.saveDepartmentHint(ctx.departmentId!);
        } catch (_) {}
      }
      return RescueAuthState(status: RescueAuthStatus.authorized, authContext: ctx);
    } on AppApiException catch (e) {
      if (e.isUnauthorized) {
        await signOut();
        return RescueAuthState(
          status: RescueAuthStatus.sessionExpired,
          errorMessage: e.message,
        );
      }
      return RescueAuthState(status: RescueAuthStatus.error, errorMessage: e.message);
    }
  }

  @override
  Future<RescueAuthState> restoreSession() async {
    final session = SupabaseBootstrap.clientOrNull?.auth.currentSession;
    if (session == null || session.accessToken.isEmpty) {
      return const RescueAuthState.unauthenticated();
    }
    return _verifyAuthorizedRescueContext();
  }

  @override
  Future<RescueAuthState> signInWithEmailPassword(String email, String password) async {
    final sb = SupabaseBootstrap.clientOrNull;
    if (sb == null) {
      return const RescueAuthState.unauthenticated(
        errorMessage: 'Supabase client is not configured. Provide SUPABASE_URL & SUPABASE_PUBLISHABLE_KEY.',
      );
    }
    try {
      final res = await sb.auth.signInWithPassword(email: email, password: password);
      if (res.session == null) {
        return const RescueAuthState.unauthenticated(errorMessage: 'No session returned from Supabase.');
      }
      return _verifyAuthorizedRescueContext();
    } on AuthException catch (e) {
      return RescueAuthState.unauthenticated(errorMessage: e.message);
    }
  }

  @override
  Future<void> signOut() async {
    try {
      await _secureStorage.clearAll();
    } catch (_) {}
    final sb = SupabaseBootstrap.clientOrNull;
    if (sb != null) {
      await sb.auth.signOut();
    }
  }
}

class RescueAuthNotifier extends StateNotifier<RescueAuthState> {
  RescueAuthNotifier(this._repo) : super(const RescueAuthState.unauthenticated()) {
    restore();
  }

  final RescueAuthRepository _repo;

  Future<void> restore() async {
    state = await _repo.restoreSession();
  }

  Future<void> signIn(String email, String password) async {
    state = const RescueAuthState(status: RescueAuthStatus.authenticating);
    state = await _repo.signInWithEmailPassword(email, password);
  }

  Future<void> refreshProfile() async {
    state = await _repo.restoreSession();
  }

  Future<void> logout() async {
    await _repo.signOut();
    state = const RescueAuthState.unauthenticated();
  }
}
