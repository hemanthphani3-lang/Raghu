# PRAVAH Replaceable Branding Assets (`frontend/shared/branding`)

These logo files are **replaceable placeholder branding assets** for **PRAVAH** (*Priority-based Resource Allocation through Visual Analysis of Hazards*). Do not hardcode raster/base64 logo blobs inside components.

## How to Replace with the Finalized Logo

1. **Web Portals (`departmental-portal`, `developer-portal`):**
   - Replace `frontend/shared/branding/pravah-logo-mark.svg` and `frontend/shared/branding/pravah-wordmark.svg` (keeping matching filenames), or swap the imported asset path inside `src/components/BrandLogo.tsx`.
2. **Mobile Applications (`civilian-app`, `rescue-app`):**
   - Replace `assets/branding/pravah_logo_mark.svg` in each Flutter app (kept in sync with this directory), then run `flutter clean && flutter pub get`.
