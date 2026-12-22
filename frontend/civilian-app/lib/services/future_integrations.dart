/// Prepared Phase 2 integration boundaries (Geolocator GPS & permission management,
/// ImagePicker camera/media upload, Sqflite offline report storage & sync, and
/// Flutter Local Notifications).
///
/// Amendment A03: By design, the Civilian app contains ZERO interactive maps,
/// MapLibre dependencies, rescue unit locations, or departmental resource overlays.
abstract class LocationAcquisitionBoundary {
  Future<String> getPermissionStatusLabel();
  Future<String> getStatusLabel();
}

class PhaseTwoLocationPlaceholder implements LocationAcquisitionBoundary {
  @override
  Future<String> getPermissionStatusLabel() async {
    return 'Location permission flow standby (Geolocator prompt activates in Phase 2)';
  }

  @override
  Future<String> getStatusLabel() async {
    return 'Automatic GPS acquisition & backend coordinate upload standby (Geolocator scheduled for Phase 2)';
  }
}

abstract class MediaPickerBoundary {
  Future<String?> selectPlaceholderAttachmentLabel();
}

class PhaseTwoMediaPickerPlaceholder implements MediaPickerBoundary {
  @override
  Future<String?> selectPlaceholderAttachmentLabel() async {
    return null;
  }
}

abstract class OfflineReportQueueBoundary {
  Future<int> queuedDraftCount();
}

class PhaseTwoSqflitePlaceholder implements OfflineReportQueueBoundary {
  @override
  Future<int> queuedDraftCount() async => 0;
}
