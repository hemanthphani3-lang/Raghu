/// Extensible incident taxonomy matching backend HazardType enum (independent of department IDs).
enum HazardCategory {
  fire('fire', 'Fire / Smoke'),
  laboratoryIndustrialFire('laboratory_industrial_fire', 'Laboratory / Industrial Fire'),
  explosion('explosion', 'Explosion Hazard'),
  trafficAccident('traffic_accident', 'Road Accident'),
  medicalEmergency('medical_emergency', 'Medical Emergency'),
  powerOutage('power_outage', 'Electrical Hazard'),
  structuralCollapse('structural_collapse', 'Structural Hazard'),
  publicSafety('public_safety', 'Public Safety Emergency'),
  transportEmergency('transport_emergency', 'Transport Emergency'),
  flood('flood', 'Flood / Waterlogging'),
  cyclone('cyclone', 'Cyclone / Storm Surge'),
  chemicalHazmat('chemical_hazmat', 'Chemical / Hazmat Leak'),
  landslide('landslide', 'Landslide'),
  marineCoastal('marine_coastal', 'Marine / Coastal Incident'),
  other('other', 'Other / Unidentified');

  const HazardCategory(this.apiValue, this.displayLabel);

  final String apiValue;
  final String displayLabel;

  static HazardCategory fromApiValue(String? raw) {
    if (raw == null) return HazardCategory.other;
    for (final val in HazardCategory.values) {
      if (val.apiValue == raw) return val;
    }
    return HazardCategory.other;
  }
}
