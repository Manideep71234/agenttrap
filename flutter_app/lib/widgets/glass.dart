import 'dart:async';
import 'dart:ui';

import 'package:flutter/material.dart';

import '../theme.dart';

/// Shared pointer position for cursor spotlight & magnetic buttons.
final ValueNotifier<Offset> appPointerNotifier = ValueNotifier<Offset>(Offset.zero);

/// Primary glass panel: RepaintBoundary + ClipRRect(24) + BackdropFilter(blur 10)
/// + translucent fill + 1px border + top-left sheen + cursor spotlight.
class GlassPanel extends StatelessWidget {
  const GlassPanel({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(20),
    this.radius = 24,
    this.blur = 10,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final double radius;
  final double blur;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final fill = isDark
        ? Colors.white.withValues(alpha: 0.08)
        : Colors.white.withValues(alpha: 0.68);
    final baseBorder = isDark
        ? Colors.white.withValues(alpha: 0.14)
        : AgentTrapTheme.lightPrimary.withValues(alpha: 0.18);
    final innerChild = Material(type: MaterialType.transparency, child: child);

    return RepaintBoundary(
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(radius),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: isDark ? 0.28 : 0.06),
              blurRadius: 24,
              offset: const Offset(0, 10),
            ),
          ],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(radius),
          child: BackdropFilter(
            filter: ImageFilter.blur(sigmaX: blur, sigmaY: blur),
            child: ValueListenableBuilder<Offset>(
              valueListenable: appPointerNotifier,
              child: innerChild,
              builder: (context, ptr, staticChild) {
                var borderColor = baseBorder;
                var sheenAlpha = isDark ? 0.10 : 0.35;
                if (ptr != Offset.zero) {
                  final box = context.findRenderObject() as RenderBox?;
                  if (box != null && box.hasSize) {
                    final center = box.localToGlobal(box.size.center(Offset.zero));
                    final dist = (ptr - center).distance;
                    final boost = (1.0 - (dist / 360.0)).clamp(0.0, 1.0);
                    borderColor = Color.lerp(
                          baseBorder,
                          (isDark ? AgentTrapTheme.darkPrimary : AgentTrapTheme.lightPrimary)
                              .withValues(alpha: 0.48),
                          boost,
                        ) ??
                        baseBorder;
                    sheenAlpha += boost * 0.08;
                  }
                }
                return Container(
                  padding: padding,
                  decoration: BoxDecoration(
                    color: fill,
                    borderRadius: BorderRadius.circular(radius),
                    border: Border.all(color: borderColor, width: 1),
                    gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [
                        Colors.white.withValues(alpha: sheenAlpha),
                        Colors.transparent,
                      ],
                    ),
                  ),
                  child: staticChild,
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}

/// Lightweight translucent card without BackdropFilter (keeps total blurs <= 6).
class TranslucentTile extends StatelessWidget {
  const TranslucentTile({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(14),
    this.radius = 20,
    this.onTap,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final double radius;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final fill = isDark
        ? Colors.white.withValues(alpha: 0.07)
        : Colors.white.withValues(alpha: 0.72);
    final border = isDark
        ? Colors.white.withValues(alpha: 0.12)
        : AgentTrapTheme.lightPrimary.withValues(alpha: 0.16);

    final inner = Container(
      padding: padding,
      decoration: BoxDecoration(
        color: fill,
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: border, width: 1),
      ),
      child: child,
    );

    if (onTap == null) return inner;
    return Material(
      color: Colors.transparent,
      child: InkWell(
        borderRadius: BorderRadius.circular(radius),
        onTap: onTap,
        child: inner,
      ),
    );
  }
}

/// Staggered fade + slide-up 24px entrance (60ms per index, easeOutCubic).
class StaggeredEntrance extends StatefulWidget {
  const StaggeredEntrance({super.key, required this.index, required this.child});

  final int index;
  final Widget child;

  @override
  State<StaggeredEntrance> createState() => _StaggeredEntranceState();
}

class _StaggeredEntranceState extends State<StaggeredEntrance> {
  bool _visible = false;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer(Duration(milliseconds: 60 * widget.index), () {
      if (mounted) setState(() => _visible = true);
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (disableAnim) return widget.child;
    return AnimatedOpacity(
      duration: const Duration(milliseconds: 320),
      curve: Curves.easeOutCubic,
      opacity: _visible ? 1.0 : 0.0,
      child: AnimatedSlide(
        duration: const Duration(milliseconds: 320),
        curve: Curves.easeOutCubic,
        offset: _visible ? Offset.zero : const Offset(0, 0.08),
        child: widget.child,
      ),
    );
  }
}

/// Magnetic pull within 60px + 0.97 tap scale feedback.
class MagneticTap extends StatefulWidget {
  const MagneticTap({super.key, required this.child});
  final Widget child;

  @override
  State<MagneticTap> createState() => _MagneticTapState();
}

class _MagneticTapState extends State<MagneticTap> {
  bool _pressed = false;

  @override
  Widget build(BuildContext context) {
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Listener(
      onPointerDown: (_) => setState(() => _pressed = true),
      onPointerUp: (_) => setState(() => _pressed = false),
      onPointerCancel: (_) => setState(() => _pressed = false),
      child: ValueListenableBuilder<Offset>(
        valueListenable: appPointerNotifier,
        builder: (context, ptr, child) {
          var pull = Offset.zero;
          if (!disableAnim && ptr != Offset.zero) {
            final box = context.findRenderObject() as RenderBox?;
            if (box != null && box.hasSize) {
              final center = box.localToGlobal(box.size.center(Offset.zero));
              final delta = ptr - center;
              if (delta.distance < 60.0 && delta.distance > 0) {
                pull = Offset(delta.dx * 0.08, delta.dy * 0.08);
              }
            }
          }
          return AnimatedScale(
            scale: (!disableAnim && _pressed) ? 0.97 : 1.0,
            duration: const Duration(milliseconds: 120),
            child: Transform.translate(offset: pull, child: child),
          );
        },
        child: widget.child,
      ),
    );
  }
}

/// Counts up numeric KPI text over 600ms (respects disableAnimations).
class AnimatedCounterText extends StatelessWidget {
  const AnimatedCounterText({
    super.key,
    required this.target,
    required this.formatter,
    this.style,
  });

  final double target;
  final String Function(double val) formatter;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    if (disableAnim) {
      return Text(formatter(target), maxLines: 1, overflow: TextOverflow.ellipsis, style: style);
    }
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0, end: target),
      duration: const Duration(milliseconds: 600),
      curve: Curves.easeOutCubic,
      builder: (_, val, _) => Text(
        formatter(val),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: style,
      ),
    );
  }
}
