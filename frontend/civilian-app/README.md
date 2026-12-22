# PRAVAH Civilian Mobile Application (`frontend/civilian-app`)

**Stack:** Flutter 3.x, Dart, Material 3, Riverpod (`flutter_riverpod`), Dio, Supabase Flutter, GoRouter, `flutter_secure_storage`, `connectivity_plus`, `flutter_svg`, `flutter_localizations`  
**Subphase 1.3 Status:** Application foundation implemented & integrated with FastAPI (`/health`, `/api/v1/auth/me`, `/api/v1/auth/guest-session`) and Supabase Auth.

## Modular Directory Layout (`lib/`)

- `core/` — Environment config (`AppEnv`), semantic Material 3 theme, hazard enum, replaceable SVG logo widget (`assets/branding/pravah_logo_mark.svg`)
- `models/` — `AppHealthStatus`, `AuthUserContext`, `GuestSessionPayload`, `CivilianReportDraft`, `AppApiException`
- `networking/` — Dio `CivilianApiClient` with Bearer token interceptor, `X-Request-ID`, retry, and `401` handling
- `services/` — Supabase bootstrap, `SecureSessionService`, `ConnectivityService`, and Phase 2 integration boundaries (`Geolocator` GPS/permissions, `ImagePicker`, `Sqflite` offline report sync, `Flutter Local Notifications`) without interactive maps or rescue location exposure
- `auth/` & `state/` — Riverpod `CivilianAuthNotifier`, `ReportDraftNotifier`, connectivity & backend health providers
- `screens/` & `navigation/` — Login/Guest entry, Home (One-Tap SOS preview + Location status), Incident Report form, History, Notifications, Profile, Settings, and `GoRouter`

## Setup & Commands

```powershell
cd frontend/civilian-app
Copy-Item .env.example .env
# Populate public values only: API_BASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY
flutter pub get
flutter analyze
flutter test
flutter run -d chrome --dart-define-from-file=.env
```
