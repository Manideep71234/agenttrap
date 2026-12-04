import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';

import '../theme.dart';

class _Star {
  _Star({
    required this.x,
    required this.y,
    required this.layer,
    required this.size,
    required this.phase,
    required this.speed,
  });

  final double x; // 0..1 normalized
  final double y; // 0..1 normalized
  final int layer; // 0=far, 1=mid, 2=near
  final double size;
  final double phase;
  final double speed;
}

class _ShootingStar {
  _ShootingStar({
    required this.startX,
    required this.startY,
    required this.vx,
    required this.vy,
    required this.bornAt,
  });

  final double startX;
  final double startY;
  final double vx;
  final double vy;
  final double bornAt;
}

/// Root animated Aurora Night / Frost background with 3 parallax star layers,
/// drifting nebula blobs, shooting stars, and smoothed cursor glow + trail.
class StarfieldBackground extends StatefulWidget {
  const StarfieldBackground({
    super.key,
    required this.isDark,
    required this.pointerNotifier,
    required this.child,
  });

  final bool isDark;
  final ValueNotifier<Offset> pointerNotifier;
  final Widget child;

  @override
  State<StarfieldBackground> createState() => _StarfieldBackgroundState();
}

class _StarfieldBackgroundState extends State<StarfieldBackground>
    with SingleTickerProviderStateMixin, WidgetsBindingObserver {
  late final Ticker _ticker;
  final ValueNotifier<double> _timeNotifier = ValueNotifier<double>(0.0);
  final List<_Star> _stars = [];
  final List<Offset> _trail = [];
  Offset _lerpedPointer = Offset.zero;
  double _lastPointerMoveAt = 0.0;
  _ShootingStar? _shooting;
  double _nextShootingAt = 5.0;
  final _rng = math.Random(42);
  Duration _lastTick = Duration.zero;
  int _starCount = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _ticker = createTicker(_onTick);
    _ticker.start();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _ticker.dispose();
    _timeNotifier.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.hidden || state == AppLifecycleState.paused) {
      if (_ticker.isActive) _ticker.stop();
    } else if (state == AppLifecycleState.resumed) {
      if (!_ticker.isActive) _ticker.start();
    }
  }

  void _ensureStars(int count) {
    if (_starCount == count) return;
    _starCount = count;
    _stars.clear();
    for (var i = 0; i < count; i++) {
      final layer = i % 3;
      _stars.add(
        _Star(
          x: _rng.nextDouble(),
          y: _rng.nextDouble(),
          layer: layer,
          size: layer == 0 ? 1.1 : (layer == 1 ? 1.8 : 2.5),
          phase: _rng.nextDouble() * math.pi * 2,
          speed: layer == 0 ? 0.008 : (layer == 1 ? 0.016 : 0.028),
        ),
      );
    }
  }

  void _onTick(Duration elapsed) {
    if ((MediaQuery.maybeDisableAnimationsOf(context) ?? false)) return;
    if (elapsed - _lastTick < const Duration(milliseconds: 16)) return; // cap ~60fps
    _lastTick = elapsed;

    final t = elapsed.inMicroseconds / 1e6;
    final target = widget.pointerNotifier.value;
    if (target != Offset.zero) {
      _lerpedPointer = Offset.lerp(_lerpedPointer, target, 0.14) ?? target;
    } else {
      // Gentle idle drift when no pointer input yet
      _lerpedPointer = Offset(
        300 + math.sin(t * 0.4) * 80,
        260 + math.cos(t * 0.3) * 60,
      );
    }

    if ((t - _lastPointerMoveAt) < 1.2 && target != Offset.zero) {
      _trail.add(_lerpedPointer);
      if (_trail.length > 8) _trail.removeAt(0);
    } else if (_trail.isNotEmpty) {
      _trail.removeAt(0);
    }

    if (t >= _nextShootingAt) {
      _shooting = _ShootingStar(
        startX: 0.15 + _rng.nextDouble() * 0.7,
        startY: 0.05 + _rng.nextDouble() * 0.3,
        vx: 0.45 + _rng.nextDouble() * 0.25,
        vy: 0.25 + _rng.nextDouble() * 0.18,
        bornAt: t,
      );
      _nextShootingAt = t + 6.0 + _rng.nextDouble() * 6.0;
    }
    if (_shooting != null && (t - _shooting!.bornAt) > 1.1) {
      _shooting = null;
    }

    _timeNotifier.value = t;
  }

  void _recordPointer(Offset pos) {
    widget.pointerNotifier.value = pos;
    _lastPointerMoveAt = _timeNotifier.value;
  }

  @override
  Widget build(BuildContext context) {
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    final width = MediaQuery.sizeOf(context).width;
    _ensureStars(width < 600 ? 140 : 260);

    return MouseRegion(
      onHover: (e) => _recordPointer(e.position),
      child: Listener(
        behavior: HitTestBehavior.translucent,
        onPointerDown: (e) => _recordPointer(e.position),
        onPointerMove: (e) => _recordPointer(e.position),
        child: Stack(
          fit: StackFit.expand,
          children: [
            RepaintBoundary(
              child: CustomPaint(
                painter: _StarfieldPainter(
                  repaint: _timeNotifier,
                  stars: _stars,
                  trail: _trail,
                  isDark: widget.isDark,
                  disableAnimations: disableAnim,
                  getTime: () => _timeNotifier.value,
                  getPointer: () => _lerpedPointer,
                  getShooting: () => _shooting,
                ),
              ),
            ),
            widget.child,
          ],
        ),
      ),
    );
  }
}

class _StarfieldPainter extends CustomPainter {
  _StarfieldPainter({
    required Listenable repaint,
    required this.stars,
    required this.trail,
    required this.isDark,
    required this.disableAnimations,
    required this.getTime,
    required this.getPointer,
    required this.getShooting,
  }) : super(repaint: repaint);

  final List<_Star> stars;
  final List<Offset> trail;
  final bool isDark;
  final bool disableAnimations;
  final double Function() getTime;
  final Offset Function() getPointer;
  final _ShootingStar? Function() getShooting;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    final t = disableAnimations ? 0.0 : getTime();
    final ptr = getPointer();

    // Base gradient
    final bgPaint = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: isDark
            ? const [AgentTrapTheme.darkBg1, AgentTrapTheme.darkBg2, AgentTrapTheme.darkBg3]
            : const [Color(0xFFFFFFFF), Color(0xFFF1F8F4), Color(0xFFE6F4EC)],
      ).createShader(rect);
    canvas.drawRect(rect, bgPaint);

    // Drifting soft nebula blobs
    final blob1 = Offset(
      size.width * (0.22 + 0.06 * math.sin(t * 0.15)),
      size.height * (0.25 + 0.05 * math.cos(t * 0.12)),
    );
    final blob2 = Offset(
      size.width * (0.78 + 0.05 * math.cos(t * 0.13)),
      size.height * (0.72 + 0.06 * math.sin(t * 0.11)),
    );
    _drawBlob(
      canvas,
      blob1,
      size.shortestSide * 0.48,
      (isDark ? AgentTrapTheme.darkPrimary : AgentTrapTheme.lightPrimary)
          .withValues(alpha: isDark ? 0.16 : 0.14),
    );
    _drawBlob(
      canvas,
      blob2,
      size.shortestSide * 0.44,
      (isDark ? AgentTrapTheme.darkCyan : AgentTrapTheme.lightAccent)
          .withValues(alpha: isDark ? 0.13 : 0.18),
    );

    // Normalized pointer (-1..1) for opposite parallax shift (12 / 24 / 40px)
    final nx = size.width > 0 ? ((ptr.dx / size.width) - 0.5) * 2 : 0.0;
    final ny = size.height > 0 ? ((ptr.dy / size.height) - 0.5) * 2 : 0.0;
    const shifts = [12.0, 24.0, 40.0];

    final starPaint = Paint();
    for (final s in stars) {
      final dy = disableAnimations ? 0.0 : (t * s.speed) % 1.0;
      final sy = ((s.y - dy) % 1.0 + 1.0) % 1.0;
      final px = s.x * size.width - nx * shifts[s.layer];
      final py = sy * size.height - ny * shifts[s.layer];
      final twinkle = disableAnimations
          ? 0.75
          : 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * (1.4 + s.layer * 0.6) + s.phase));
      starPaint.color = (isDark
              ? (s.layer == 2 ? AgentTrapTheme.darkAccent : Colors.white)
              : AgentTrapTheme.lightPrimary)
          .withValues(alpha: (isDark ? 0.75 : 0.25) * twinkle);
      canvas.drawCircle(Offset(px, py), s.size, starPaint);
    }

    // Rare shooting star
    final sh = disableAnimations ? null : getShooting();
    if (sh != null) {
      final age = t - sh.bornAt;
      final head = Offset(
        (sh.startX + sh.vx * age) * size.width,
        (sh.startY + sh.vy * age) * size.height,
      );
      final tail = Offset(
        head.dx - sh.vx * size.width * 0.12,
        head.dy - sh.vy * size.height * 0.12,
      );
      final alpha = (1.0 - (age / 1.1)).clamp(0.0, 1.0);
      final shPaint = Paint()
        ..strokeWidth = 2.0
        ..strokeCap = StrokeCap.round
        ..shader = LinearGradient(
          colors: [
            Colors.transparent,
            (isDark ? AgentTrapTheme.darkCyan : AgentTrapTheme.lightPrimary)
                .withValues(alpha: alpha * 0.9),
          ],
        ).createShader(Rect.fromPoints(tail, head));
      canvas.drawLine(tail, head, shPaint);
    }

    // Cursor glow (240px radial) + bright dot + 8-point fading trail
    if (!disableAnimations && ptr != Offset.zero) {
      _drawBlob(
        canvas,
        ptr,
        120.0,
        (isDark ? AgentTrapTheme.darkPrimary : AgentTrapTheme.lightPrimary)
            .withValues(alpha: 0.18),
      );
      for (var i = 0; i < trail.length; i++) {
        final frac = (i + 1) / trail.length;
        canvas.drawCircle(
          trail[i],
          1.5 + frac * 2.0,
          Paint()
            ..color = (isDark ? AgentTrapTheme.darkAccent : AgentTrapTheme.lightPrimary)
                .withValues(alpha: frac * 0.35),
        );
      }
      canvas.drawCircle(
        ptr,
        3.0,
        Paint()
          ..color = (isDark ? AgentTrapTheme.darkAccent : AgentTrapTheme.lightPrimary)
              .withValues(alpha: 0.85),
      );
    }
  }

  void _drawBlob(Canvas canvas, Offset center, double radius, Color color) {
    final p = Paint()
      ..shader = RadialGradient(
        colors: [color, Colors.transparent],
      ).createShader(Rect.fromCircle(center: center, radius: radius));
    canvas.drawCircle(center, radius, p);
  }

  @override
  bool shouldRepaint(covariant _StarfieldPainter oldDelegate) =>
      oldDelegate.isDark != isDark || oldDelegate.disableAnimations != disableAnimations;
}
