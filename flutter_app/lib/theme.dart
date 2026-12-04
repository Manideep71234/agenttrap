import 'package:flutter/material.dart';

class AgentTrapTheme {
  // Aurora Night (dark)
  static const Color darkBg1 = Color(0xFF07110D);
  static const Color darkBg2 = Color(0xFF0B1F17);
  static const Color darkBg3 = Color(0xFF0A1A2A);
  static const Color darkPrimary = Color(0xFF34D399);
  static const Color darkAccent = Color(0xFFA7F3D0);
  static const Color darkCyan = Color(0xFF67E8F9);
  static const Color darkText = Color(0xFFE8F5EE);
  static const Color darkError = Color(0xFFFB7185);

  // Frost (light)
  static const Color lightBg = Color(0xFFFFFFFF);
  static const Color lightSurface = Color(0xFFF1F8F4);
  static const Color lightPrimary = Color(0xFF2E9E5B);
  static const Color lightContainer = Color(0xFFDFF3E6);
  static const Color lightAccent = Color(0xFFA5D6A7);
  static const Color lightText = Color(0xFF1B2B22);
  static const Color lightError = Color(0xFFD64545);

  static ThemeData auroraNight() {
    final baseScheme = ColorScheme.fromSeed(
      seedColor: darkPrimary,
      brightness: Brightness.dark,
    );
    final scheme = baseScheme.copyWith(
      primary: darkPrimary,
      onPrimary: darkBg1,
      primaryContainer: darkPrimary.withValues(alpha: 0.2),
      onPrimaryContainer: darkAccent,
      secondary: darkCyan,
      onSecondary: darkBg1,
      surface: darkBg2,
      onSurface: darkText,
      error: darkError,
      onError: darkBg1,
    );
    final baseText = Typography.material2021().white.apply(
          bodyColor: darkText,
          displayColor: darkText,
        );
    return _buildTheme(scheme, baseText, isDark: true);
  }

  static ThemeData frost() {
    final baseScheme = ColorScheme.fromSeed(
      seedColor: const Color(0xFF4CAF50),
      brightness: Brightness.light,
    );
    final scheme = baseScheme.copyWith(
      primary: lightPrimary,
      onPrimary: Colors.white,
      primaryContainer: lightContainer,
      onPrimaryContainer: lightText,
      secondary: lightAccent,
      onSecondary: lightText,
      surface: lightSurface,
      onSurface: lightText,
      error: lightError,
      onError: Colors.white,
    );
    final baseText = Typography.material2021().black.apply(
          bodyColor: lightText,
          displayColor: lightText,
        );
    return _buildTheme(scheme, baseText, isDark: false);
  }

  static ThemeData _buildTheme(
    ColorScheme scheme,
    TextTheme baseText, {
    required bool isDark,
  }) {
    final textCol = isDark ? darkText : lightText;
    final fillCol = isDark ? Colors.black.withValues(alpha: 0.35) : Colors.white.withValues(alpha: 0.78);
    final borderCol = isDark ? Colors.white.withValues(alpha: 0.14) : lightPrimary.withValues(alpha: 0.22);

    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: Colors.transparent,
      dividerTheme: DividerThemeData(
        color: isDark ? Colors.white.withValues(alpha: 0.1) : lightAccent.withValues(alpha: 0.35),
        thickness: 1,
        space: 1,
      ),
      cardTheme: CardThemeData(
        color: Colors.transparent,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: fillCol,
        constraints: const BoxConstraints(minHeight: 56),
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: BorderSide(color: borderCol),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: BorderSide(color: borderCol),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: BorderSide(color: scheme.primary, width: 2),
        ),
      ),
      sliderTheme: const SliderThemeData(
        thumbShape: RoundSliderThumbShape(enabledThumbRadius: 12),
        overlayShape: RoundSliderOverlayShape(overlayRadius: 22),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: isDark
            ? darkBg1.withValues(alpha: 0.72)
            : lightSurface.withValues(alpha: 0.85),
        indicatorColor: isDark ? darkPrimary.withValues(alpha: 0.22) : lightContainer,
        labelTextStyle: WidgetStateProperty.all(
          TextStyle(color: textCol, fontWeight: FontWeight.w600, fontSize: 12),
        ),
      ),
      textTheme: baseText.copyWith(
        titleMedium: baseText.titleMedium?.copyWith(fontWeight: FontWeight.w700, height: 1.4),
        bodyMedium: baseText.bodyMedium?.copyWith(height: 1.4),
        labelSmall: baseText.labelSmall?.copyWith(
          color: textCol.withValues(alpha: 0.78),
          height: 1.4,
        ),
      ),
    );
  }
}
