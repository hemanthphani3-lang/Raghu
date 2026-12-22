import 'package:flutter/material.dart';

class PravahColors {
  const PravahColors._();

  static const Color emergencyRed = Color(0xFFDC2626);
  static const Color emergencyRedSoft = Color(0xFFFEF2F2);
  static const Color highOrange = Color(0xFFEA580C);
  static const Color highOrangeSoft = Color(0xFFFFF7ED);
  static const Color moderateAmber = Color(0xFFD97706);
  static const Color moderateAmberSoft = Color(0xFFFFFBEB);
  static const Color operationalBlue = Color(0xFF2563EB);
  static const Color operationalBlueSoft = Color(0xFFEFF6FF);
  static const Color operationalGreen = Color(0xFF16A34A);
  static const Color operationalGreenSoft = Color(0xFFECFDF5);

  static const Color slate900 = Color(0xFF0F172A);
  static const Color slate700 = Color(0xFF334155);
  static const Color slate500 = Color(0xFF64748B);
  static const Color slate200 = Color(0xFFE2E8F0);
  static const Color slate50 = Color(0xFFF8FAFC);
}

ThemeData buildPravahCivilianTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: PravahColors.operationalBlue,
    brightness: Brightness.light,
    primary: PravahColors.operationalBlue,
    error: PravahColors.emergencyRed,
    surface: Colors.white,
  );

  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: PravahColors.slate50,
    appBarTheme: const AppBarTheme(
      backgroundColor: PravahColors.slate900,
      foregroundColor: Colors.white,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: PravahColors.slate200),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: PravahColors.slate200),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: PravahColors.slate200),
      ),
    ),
  );
}
