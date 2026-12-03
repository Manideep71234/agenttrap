import 'package:flutter/material.dart';

class AgentTrapTheme {
  static const Color background = Color(0xFFFFFFFF);
  static const Color surface = Color(0xFFF1F8F4);
  static const Color primary = Color(0xFF2E9E5B);
  static const Color container = Color(0xFFDFF3E6);
  static const Color accent = Color(0xFFA5D6A7);
  static const Color text = Color(0xFF1B2B22);
  static const Color error = Color(0xFFD64545);

  static ThemeData light() {
    final baseScheme = ColorScheme.fromSeed(
      seedColor: const Color(0xFF4CAF50),
      brightness: Brightness.light,
    );
    final scheme = baseScheme.copyWith(
      primary: primary,
      onPrimary: Colors.white,
      primaryContainer: container,
      onPrimaryContainer: text,
      secondary: accent,
      onSecondary: text,
      surface: surface,
      surfaceContainerLow: surface,
      onSurface: text,
      error: error,
      onError: Colors.white,
    );

    final baseText = Typography.material2021().black.apply(
          bodyColor: text,
          displayColor: text,
        );

    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: background,
      dividerTheme: DividerThemeData(
        color: accent.withValues(alpha: 0.35),
        thickness: 1,
        space: 1,
      ),
      cardTheme: CardThemeData(
        color: surface,
        elevation: 0.5,
        shadowColor: text.withValues(alpha: 0.08),
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        constraints: const BoxConstraints(minHeight: 56),
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: BorderSide.none,
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: BorderSide.none,
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(16),
          borderSide: const BorderSide(color: primary, width: 2),
        ),
      ),
      sliderTheme: const SliderThemeData(
        thumbShape: RoundSliderThumbShape(enabledThumbRadius: 12),
        overlayShape: RoundSliderOverlayShape(overlayRadius: 22),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: surface,
        indicatorColor: container,
        labelTextStyle: WidgetStateProperty.all(
          const TextStyle(color: text, fontWeight: FontWeight.w600, fontSize: 12),
        ),
      ),
      textTheme: baseText.copyWith(
        titleMedium: baseText.titleMedium?.copyWith(
          fontWeight: FontWeight.w700,
          height: 1.4,
        ),
        bodyMedium: baseText.bodyMedium?.copyWith(height: 1.4),
        labelSmall: baseText.labelSmall?.copyWith(
          color: text.withValues(alpha: 0.72),
          height: 1.4,
        ),
      ),
    );
  }
}
