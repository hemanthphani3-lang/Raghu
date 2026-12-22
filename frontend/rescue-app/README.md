# PRAVAH Universal Rescue Team Mobile App (`frontend/rescue-app`)

**Stack:** Flutter 3.x, Dart, Material 3, Riverpod (`flutter_riverpod`), Dio, Supabase Flutter, GoRouter, `flutter_secure_storage`, `connectivity_plus`, `flutter_svg`, `flutter_localizations`  
**Subphase 1.3 Status:** One shared universal mobile app integrated with Supabase Auth and `GET /api/v1/auth/me` across all five active Visakhapatnam departments.

## Universal Multi-Department Design

- Single Flutter codebase shared by **Police Department**, **Fire and Emergency Services**, **Medical and Health Services**, **Transport Department**, and **APEPDCL**.
- Department identity, rescue team assignment, and authorized capabilities derive strictly from `GET /api/v1/auth/me` after login — manual department switching is disabled.
- Civilians and non-rescue roles are denied workspace entry cleanly.

## Setup & Commands

```powershell
cd frontend/rescue-app
Copy-Item .env.example .env
# Populate public values only: API_BASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY
flutter pub get
flutter analyze
flutter test
flutter run -d chrome --dart-define-from-file=.env
```
