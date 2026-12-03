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
      onSurface: text,
      error: error,
      onError: Colors.white,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: background,
      cardTheme: CardThemeData(
        color: surface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: accent.withValues(alpha: 0.45)),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: surface,
        indicatorColor: container,
        labelTextStyle: WidgetStateProperty.all(
          const TextStyle(color: text, fontWeight: FontWeight.w600, fontSize: 12),
        ),
      ),
      textTheme: Typography.material2021().black.apply(
            bodyColor: text,
            displayColor: text,
          ),
    );
  }
}
