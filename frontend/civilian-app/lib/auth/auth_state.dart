import '../models/auth_context.dart';

enum CivilianSessionMode {
  unauthenticated,
  authenticating,
  authenticated,
  guestRestricted,
  sessionExpired,
  error,
}

class CivilianAuthState {
  const CivilianAuthState({
    required this.mode,
    this.userContext,
    this.guestSession,
    this.errorMessage,
  });

  const CivilianAuthState.unauthenticated({String? errorMessage})
      : this(
          mode: errorMessage == null
              ? CivilianSessionMode.unauthenticated
              : CivilianSessionMode.error,
          errorMessage: errorMessage,
        );

  final CivilianSessionMode mode;
  final AuthUserContext? userContext;
  final GuestSessionPayload? guestSession;
  final String? errorMessage;

  bool get isSignedInOrGuest =>
      mode == CivilianSessionMode.authenticated ||
      mode == CivilianSessionMode.guestRestricted;

  bool get isGuest => mode == CivilianSessionMode.guestRestricted;
}
