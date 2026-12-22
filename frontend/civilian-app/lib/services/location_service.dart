import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';

import '../models/report_draft.dart';

abstract class CivilianLocationService {
  Future<CapturedLocationSnapshot> acquireBestEffortLocation({bool urgent = false});
}

/// Acquires fresh GPS location via Geolocator, attempts alternative medium accuracy if
/// high accuracy times out, falls back to last-known position with uncertainty metadata,
/// and preserves reports cleanly when GPS is unavailable without stalling emergency dispatch.
///
/// Amendment A03: Zero interactive maps or geospatial layers are present here.
class GeolocatorLocationService implements CivilianLocationService {
  @override
  Future<CapturedLocationSnapshot> acquireBestEffortLocation({bool urgent = false}) async {
    final now = DateTime.now().toUtc();
    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) {
        return _fallbackLastKnownOrUnavailable(
          now,
          reason: 'Device location service disabled; checked last-known coordinates.',
        );
      }

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }

      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        return _fallbackLastKnownOrUnavailable(
          now,
          reason: 'Location permission denied; report flagged for location assistance.',
        );
      }

      try {
        final pos = await Geolocator.getCurrentPosition(
          locationSettings: LocationSettings(
            accuracy: urgent ? LocationAccuracy.medium : LocationAccuracy.high,
            timeLimit: Duration(seconds: urgent ? 4 : 7),
          ),
        );

        return CapturedLocationSnapshot(
          latitude: pos.latitude,
          longitude: pos.longitude,
          accuracyMeters: pos.accuracy,
          capturedAt: pos.timestamp.toUtc(),
          source: 'gps',
          isLastKnownLocation: false,
          locationUnavailable: false,
          requiresLocationAssistance: pos.accuracy > 250,
          uncertaintyNote: pos.accuracy > 250
              ? 'Wide GPS accuracy radius (${pos.accuracy.toStringAsFixed(0)}m).'
              : null,
        );
      } catch (_) {
        // Attempt permitted alternative coarse/network location fix when primary times out
        if (!urgent) {
          try {
            final altPos = await Geolocator.getCurrentPosition(
              locationSettings: const LocationSettings(
                accuracy: LocationAccuracy.low,
                timeLimit: Duration(seconds: 3),
              ),
            );
            return CapturedLocationSnapshot(
              latitude: altPos.latitude,
              longitude: altPos.longitude,
              accuracyMeters: altPos.accuracy,
              capturedAt: altPos.timestamp.toUtc(),
              source: 'alternative_network_location',
              isLastKnownLocation: false,
              locationUnavailable: false,
              requiresLocationAssistance: altPos.accuracy > 250,
              uncertaintyNote:
                  'Acquired via alternative location provider (radius ${altPos.accuracy.toStringAsFixed(0)}m).',
            );
          } catch (_) {
            // Proceed to last-known fallback
          }
        }
      }

      return _fallbackLastKnownOrUnavailable(
        now,
        reason: 'Fresh GPS timed out; fell back safely without blocking emergency submission.',
      );
    } catch (_) {
      return _fallbackLastKnownOrUnavailable(
        now,
        reason: 'Location acquisition failed; preserved report for dispatcher location assistance.',
      );
    }
  }

  Future<CapturedLocationSnapshot> _fallbackLastKnownOrUnavailable(
    DateTime now, {
    required String reason,
  }) async {
    if (!kIsWeb) {
      try {
        final lastKnown = await Geolocator.getLastKnownPosition();
        if (lastKnown != null) {
          return CapturedLocationSnapshot(
            latitude: lastKnown.latitude,
            longitude: lastKnown.longitude,
            accuracyMeters: lastKnown.accuracy,
            capturedAt: lastKnown.timestamp.toUtc(),
            source: 'last_known_location',
            isLastKnownLocation: true,
            locationUnavailable: false,
            requiresLocationAssistance: true,
            uncertaintyNote:
                'Used last known coordinates ($reason). Requires dispatcher confirmation.',
          );
        }
      } catch (_) {
        // Proceed to location_unavailable fallback below
      }
    }

    return CapturedLocationSnapshot(
      latitude: null,
      longitude: null,
      accuracyMeters: null,
      capturedAt: now,
      source: 'unavailable',
      isLastKnownLocation: false,
      locationUnavailable: true,
      requiresLocationAssistance: true,
      uncertaintyNote: reason,
    );
  }
}
