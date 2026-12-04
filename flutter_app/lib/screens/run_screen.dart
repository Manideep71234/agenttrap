import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import '../widgets/glass.dart';

class RunScreen extends ConsumerStatefulWidget {
  const RunScreen({super.key});

  @override
  ConsumerState<RunScreen> createState() => _RunScreenState();
}

class _RunScreenState extends ConsumerState<RunScreen> {
  final _repoCtrl = TextEditingController(
    text: 'https://github.com/pallets/itsdangerous.git',
  );
  final _commitCtrl = TextEditingController(
    text: '672971d66a2ef9f85151e53283113f33d642dabd',
  );
  double _count = 3;

  @override
  void dispose() {
    _repoCtrl.dispose();
    _commitCtrl.dispose();
    super.dispose();
  }

  Color _statusColor(BuildContext context, String status) {
    final cs = Theme.of(context).colorScheme;
    if (status == 'FAILED' || status == 'CANCELLED') return cs.error;
    return cs.primary;
  }

  @override
  Widget build(BuildContext context) {
    final st = ref.watch(factoryProvider);
    final notifier = ref.read(factoryProvider.notifier);
    final report = st.report;
    final isRunning = st.activeJobId != null;
    final isStatic = st.isStaticDemo;
    final controlsDisabled = isRunning || isStatic;
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    final animDur = disableAnim ? Duration.zero : const Duration(milliseconds: 200);
    final textTheme = Theme.of(context).textTheme;
    final cs = Theme.of(context).colorScheme;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    const steps = [
      'AST SCAN',
      'TRAP SYNTHESIS',
      'HARBOR EMIT',
      '5-GATE VERIFY',
    ];

    final tasks = report?.tasks ?? [];

    return LayoutBuilder(
      builder: (context, constraints) {
        final wide = constraints.maxWidth >= 600;
        final pad = wide ? 24.0 : 16.0;
        final veryNarrow = constraints.maxWidth < 360;

        return RefreshIndicator(
          onRefresh: notifier.refreshAll,
          child: ListView(
            padding: EdgeInsets.all(pad),
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      'Pipeline Launcher',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: textTheme.titleMedium,
                    ),
                  ),
                  const SizedBox(width: 8),
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      _PulseStatusPill(
                        label: st.statusLabel,
                        isRunning: isRunning || st.isReplaying,
                        color: _statusColor(context, st.statusLabel),
                      ),
                      const SizedBox(width: 4),
                      MenuAnchor(
                        menuChildren: [
                          MenuItemButton(
                            onPressed: () {
                              final cmd =
                                  'uv run agenttrap analyze && uv run agenttrap generate --count ${_count.round()} --resume && uv run agenttrap validate --resume && uv run agenttrap build && uv run agenttrap report';
                              Clipboard.setData(ClipboardData(text: cmd));
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('Copied full CLI pipeline')),
                              );
                            },
                            child: const Text('Copy full pipeline CLI'),
                          ),
                          MenuItemButton(
                            onPressed: () {
                              Clipboard.setData(
                                const ClipboardData(text: 'uv run agenttrap analyze'),
                              );
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('Copied: uv run agenttrap analyze')),
                              );
                            },
                            child: const Text('Copy analyze CLI'),
                          ),
                          MenuItemButton(
                            onPressed: () {
                              Clipboard.setData(
                                const ClipboardData(text: 'uv run agenttrap build'),
                              );
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(content: Text('Copied: uv run agenttrap build')),
                              );
                            },
                            child: const Text('Copy build CLI'),
                          ),
                        ],
                        builder: (_, ctrl, _) => IconButton(
                          tooltip: 'Copy command',
                          constraints: const BoxConstraints(minWidth: 48, minHeight: 48),
                          icon: const Icon(Icons.terminal),
                          onPressed: () => ctrl.isOpen ? ctrl.close() : ctrl.open(),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: 8),
              StaggeredEntrance(
                index: 0,
                child: GlassPanel(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      SizedBox(
                        width: double.infinity,
                        child: SegmentedButton<bool>(
                          segments: const [
                            ButtonSegment(
                              value: false,
                              icon: Icon(Icons.bolt),
                              label: Text('Live'),
                            ),
                            ButtonSegment(
                              value: true,
                              icon: Icon(Icons.replay_circle_filled_outlined),
                              label: Text('Offline'),
                            ),
                          ],
                          selected: {st.offlineMode},
                          onSelectionChanged: (sel) => notifier.setOfflineMode(sel.first),
                        ),
                      ),
                      const SizedBox(height: 12),
                      SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        child: Row(
                          children: [
                            ActionChip(
                              label: const Text('itsdangerous'),
                              onPressed: () {
                                _repoCtrl.text = 'https://github.com/pallets/itsdangerous.git';
                                _commitCtrl.text = '672971d66a2ef9f85151e53283113f33d642dabd';
                              },
                            ),
                            const SizedBox(width: 8),
                            ActionChip(
                              label: const Text('typer'),
                              onPressed: () {
                                _repoCtrl.text = 'https://github.com/fastapi/typer.git';
                                _commitCtrl.text = '';
                              },
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),
                      Tooltip(
                        message: _repoCtrl.text,
                        child: TextField(
                          controller: _repoCtrl,
                          maxLines: 1,
                          decoration: const InputDecoration(
                            labelText: 'Repository URL',
                            helperText: 'Strict https://github.com/<owner>/<repo> URL',
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),
                      AnimatedSize(
                        duration: animDur,
                        child: Theme(
                          data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
                          child: ExpansionTile(
                            tilePadding: EdgeInsets.zero,
                            title: Text('Advanced', style: textTheme.bodyMedium),
                            children: [
                              const SizedBox(height: 4),
                              TextField(
                                controller: _commitCtrl,
                                maxLines: 1,
                                decoration: const InputDecoration(
                                  labelText: 'Base Commit',
                                  helperText: 'Optional 7-40 hex SHA',
                                ),
                              ),
                              const SizedBox(height: 8),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('Task count', style: textTheme.bodyMedium),
                          Text(
                            '${_count.round()}',
                            style: textTheme.titleMedium?.copyWith(color: cs.primary),
                          ),
                        ],
                      ),
                      Slider(
                        value: _count,
                        min: 1,
                        max: 20,
                        divisions: 19,
                        label: '${_count.round()}',
                        onChanged: (v) => setState(() => _count = v),
                      ),
                      const SizedBox(height: 12),
                      Tooltip(
                        message: isStatic
                            ? 'Static demo: run locally with uv run agenttrap generate --count ${_count.round()} --resume && uv run agenttrap validate --resume'
                            : '',
                        child: MagneticTap(
                          child: SizedBox(
                            height: 52,
                            width: double.infinity,
                            child: FilledButton.icon(
                              onPressed: controlsDisabled
                                  ? null
                                  : () async {
                                      await notifier.launchRun(
                                        repoUrl: _repoCtrl.text,
                                        commit: _commitCtrl.text,
                                        count: _count.round(),
                                      );
                                      if (context.mounted) {
                                        ScaffoldMessenger.of(context).showSnackBar(
                                          SnackBar(
                                            content: Text(
                                              st.offlineMode
                                                  ? 'Replaying offline fixtures...'
                                                  : 'Launched live pipeline...',
                                            ),
                                          ),
                                        );
                                      }
                                    },
                              icon: const Icon(Icons.play_arrow),
                              label: Text(st.offlineMode ? 'Replay Offline Demo' : 'Launch Run'),
                            ),
                          ),
                        ),
                      ),
                      if (isStatic) ...[
                        const SizedBox(height: 8),
                        MagneticTap(
                          child: SizedBox(
                            height: 48,
                            width: double.infinity,
                            child: FilledButton.tonalIcon(
                              onPressed: st.isReplaying ? null : notifier.replayStaticDemo,
                              icon: const Icon(Icons.replay),
                              label: Text(
                                st.isReplaying ? 'Replaying demo...' : 'Replay demo (replayed)',
                              ),
                            ),
                          ),
                        ),
                      ],
                      if (isRunning) ...[
                        const SizedBox(height: 8),
                        Tooltip(
                          message: isStatic ? 'Static demo: no live job to cancel' : '',
                          child: SizedBox(
                            height: 48,
                            child: OutlinedButton.icon(
                              onPressed: isStatic ? null : notifier.cancelRun,
                              icon: const Icon(Icons.stop),
                              label: const Text('Cancel'),
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 12),
                      const Divider(),
                      const SizedBox(height: 12),
                      _buildActionButtons(context, ref, controlsDisabled, isStatic, veryNarrow),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 20),
              Text('Pipeline Progress', style: textTheme.titleMedium),
              const SizedBox(height: 8),
              StaggeredEntrance(
                index: 1,
                child: GlassPanel(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _AnimatedProgressSweep(
                        active: isRunning || st.isReplaying,
                        progress: (isRunning || st.isReplaying)
                            ? ((st.activeStep + 0.5) / steps.length).clamp(0.05, 1.0)
                            : (st.activeStep >= steps.length ? 1.0 : 0.0),
                      ),
                      const SizedBox(height: 12),
                      wide
                          ? Row(
                              children: List.generate(steps.length, (i) {
                                return Expanded(
                                  child: Padding(
                                    padding: EdgeInsets.only(right: i < 3 ? 8 : 0),
                                    child: _StepTile(
                                      title: steps[i],
                                      done: st.activeStep > i,
                                      active: st.activeStep == i && (isRunning || st.isReplaying),
                                      vertical: false,
                                    ),
                                  ),
                                );
                              }),
                            )
                          : Column(
                              children: List.generate(steps.length, (i) {
                                return Padding(
                                  padding: EdgeInsets.only(bottom: i < 3 ? 8 : 0),
                                  child: _StepTile(
                                    title: steps[i],
                                    done: st.activeStep > i,
                                    active: st.activeStep == i && (isRunning || st.isReplaying),
                                    vertical: true,
                                  ),
                                );
                              }),
                            ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 20),
              Text('Results', style: textTheme.titleMedium),
              const SizedBox(height: 8),
              GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                  maxCrossAxisExtent: 200,
                  mainAxisExtent: 122,
                  crossAxisSpacing: 12,
                  mainAxisSpacing: 12,
                ),
                itemCount: 8,
                itemBuilder: (_, idx) {
                  final items = [
                    ('Accepted', (report?.accepted ?? 0).toDouble(), (double v) => '${v.round()}/${report?.totalTasks ?? 0}', Icons.task_alt),
                    ('Mutation Kill', report != null ? report.avgMutationKillRate * 100 : 0.0, (double v) => '${v.round()}%', Icons.bug_report_outlined),
                    ('G1 Nop Fail', _pctNum(tasks, (v) => v.gate1NopReward == 0.0), (double v) => '${v.round()}%', Icons.block),
                    ('G2 Oracle Pass', _pctNum(tasks, (v) => v.gate2OracleReward == 1.0), (double v) => '${v.round()}%', Icons.verified),
                    ('G3 Shortcut Kill', _pctNum(tasks, (v) => v.gate3AllZero), (double v) => '${v.round()}%', Icons.security),
                    ('G4 Diversity', _pctNum(tasks, (v) => v.gate4DiversityPassed), (double v) => '${v.round()}%', Icons.diversity_3),
                    ('G5 Flakiness OK', _pctNum(tasks, (v) => v.gate5FlakinessPassed), (double v) => '${v.round()}%', Icons.repeat),
                    (
                      'Synthesis failed: ${report?.synthesisFailed ?? 0} · Gate rejected: ${report?.rejected ?? 0}',
                      ((report?.synthesisFailed ?? 0) + (report?.rejected ?? 0)).toDouble(),
                      (double v) => '${v.round()}',
                      Icons.warning_amber_rounded,
                    ),
                  ];
                  final (label, targetVal, fmt, icon) = items[idx];
                  return StaggeredEntrance(
                    index: 2 + (idx ~/ 2),
                    child: _kpiCard(context, label, targetVal, fmt, icon),
                  );
                },
              ),
              const SizedBox(height: 20),
              Text('Execution Log', style: textTheme.titleMedium),
              const SizedBox(height: 8),
              StaggeredEntrance(
                index: 6,
                child: GlassPanel(
                  padding: const EdgeInsets.all(20),
                  child: Container(
                    width: double.infinity,
                    constraints: const BoxConstraints(minHeight: 80, maxHeight: 200),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: isDark
                          ? Colors.black.withValues(alpha: 0.55)
                          : const Color(0xFF0A1A14).withValues(alpha: 0.90),
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(
                        color: cs.primary.withValues(alpha: 0.18),
                      ),
                    ),
                    child: SingleChildScrollView(
                      child: SelectableText(
                        st.logs.isEmpty ? 'No active run yet.' : st.logs.join('\n'),
                        style: const TextStyle(
                          fontFamily: 'monospace',
                          fontSize: 12,
                          height: 1.4,
                          color: Color(0xFFE8F5EE),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildActionButtons(
    BuildContext context,
    WidgetRef ref,
    bool disabled,
    bool isStatic,
    bool stacked,
  ) {
    final notifier = ref.read(factoryProvider.notifier);
    final analyzeBtn = Tooltip(
      message: isStatic ? 'Static demo: run locally with uv run agenttrap analyze' : '',
      child: MagneticTap(
        child: SizedBox(
          height: 48,
          width: double.infinity,
          child: FilledButton.tonalIcon(
            onPressed: disabled
                ? null
                : () async {
                    final res = await ref.read(apiClientProvider).analyzeRepo();
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            'Analyzed: ${res['modules']} modules, ${res['pass_to_pass']} pass_to_pass',
                          ),
                        ),
                      );
                    }
                  },
            icon: const Icon(Icons.search),
            label: const Text('Analyze'),
          ),
        ),
      ),
    );
    final buildBtn = Tooltip(
      message: isStatic ? 'Static demo: run locally with uv run agenttrap build' : '',
      child: MagneticTap(
        child: SizedBox(
          height: 48,
          width: double.infinity,
          child: FilledButton.tonalIcon(
            onPressed: disabled
                ? null
                : () async {
                    final res = await ref.read(apiClientProvider).buildDataset();
                    await notifier.refreshAll();
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(content: Text('Built dataset/: ${res['exported']} tasks')),
                      );
                    }
                  },
            icon: const Icon(Icons.inventory_2_outlined),
            label: const Text('Build'),
          ),
        ),
      ),
    );
    if (stacked) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [analyzeBtn, const SizedBox(height: 8), buildBtn],
      );
    }
    return Row(
      children: [
        Expanded(child: analyzeBtn),
        const SizedBox(width: 8),
        Expanded(child: buildBtn),
      ],
    );
  }

  double _pctNum(List<dynamic> tasks, bool Function(dynamic v) pred) {
    final withVal = tasks.where((t) => t.validation != null).toList();
    if (withVal.isEmpty) return 0.0;
    final ok = withVal.where((t) => pred(t.validation)).length;
    return (ok / withVal.length) * 100.0;
  }

  Widget _kpiCard(
    BuildContext context,
    String label,
    double targetVal,
    String Function(double) formatter,
    IconData icon,
  ) {
    final tt = Theme.of(context).textTheme;
    final cs = Theme.of(context).colorScheme;
    return TranslucentTile(
      padding: const EdgeInsets.all(14),
      radius: 20,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          CircleAvatar(
            radius: 16,
            backgroundColor: cs.primary.withValues(alpha: 0.16),
            child: Icon(icon, size: 18, color: cs.primary),
          ),
          AnimatedCounterText(
            target: targetVal,
            formatter: formatter,
            style: tt.headlineSmall?.copyWith(fontWeight: FontWeight.w800),
          ),
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: tt.labelSmall,
          ),
        ],
      ),
    );
  }
}

class _PulseStatusPill extends StatefulWidget {
  const _PulseStatusPill({
    required this.label,
    required this.isRunning,
    required this.color,
  });

  final String label;
  final bool isRunning;
  final Color color;

  @override
  State<_PulseStatusPill> createState() => _PulseStatusPillState();
}

class _PulseStatusPillState extends State<_PulseStatusPill> with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 1400));
    if (widget.isRunning) _ctrl.repeat();
  }

  @override
  void didUpdateWidget(covariant _PulseStatusPill oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.isRunning && !_ctrl.isAnimating) {
      _ctrl.repeat();
    } else if (!widget.isRunning && _ctrl.isAnimating) {
      _ctrl.stop();
    }
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Stack(
      alignment: Alignment.center,
      children: [
        if (widget.isRunning && !disableAnim)
          AnimatedBuilder(
            animation: _ctrl,
            builder: (_, _) {
              final v = _ctrl.value;
              return Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(
                    color: widget.color.withValues(alpha: (1.0 - v) * 0.65),
                    width: 1.5 + v * 2.5,
                  ),
                ),
                child: Opacity(opacity: 0, child: Text(widget.label)),
              );
            },
          ),
        Chip(
          visualDensity: VisualDensity.compact,
          avatar: Icon(
            widget.isRunning ? Icons.sync : Icons.verified_outlined,
            size: 16,
            color: widget.color,
          ),
          label: Text(widget.label),
        ),
      ],
    );
  }
}

class _AnimatedProgressSweep extends StatefulWidget {
  const _AnimatedProgressSweep({required this.active, required this.progress});
  final bool active;
  final double progress;

  @override
  State<_AnimatedProgressSweep> createState() => _AnimatedProgressSweepState();
}

class _AnimatedProgressSweepState extends State<_AnimatedProgressSweep>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 1600));
    if (widget.active) _ctrl.repeat();
  }

  @override
  void didUpdateWidget(covariant _AnimatedProgressSweep oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.active && !_ctrl.isAnimating) {
      _ctrl.repeat();
    } else if (!widget.active && _ctrl.isAnimating) {
      _ctrl.stop();
    }
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return ClipRRect(
      borderRadius: BorderRadius.circular(4),
      child: SizedBox(
        height: 4,
        child: Stack(
          fit: StackFit.expand,
          children: [
            ColoredBox(color: cs.onSurface.withValues(alpha: 0.10)),
            FractionallySizedBox(
              alignment: Alignment.centerLeft,
              widthFactor: widget.progress.clamp(0.0, 1.0),
              child: (widget.active && !disableAnim)
                  ? AnimatedBuilder(
                      animation: _ctrl,
                      builder: (_, _) => DecoratedBox(
                        decoration: BoxDecoration(
                          gradient: LinearGradient(
                            begin: Alignment(-1.5 + _ctrl.value * 3.0, 0),
                            end: Alignment(-0.5 + _ctrl.value * 3.0, 0),
                            colors: [cs.primary, cs.secondary, cs.primary],
                          ),
                        ),
                      ),
                    )
                  : ColoredBox(color: cs.primary),
            ),
          ],
        ),
      ),
    );
  }
}

class _StepTile extends StatelessWidget {
  const _StepTile({
    required this.title,
    required this.done,
    required this.active,
    required this.vertical,
  });

  final String title;
  final bool done;
  final bool active;
  final bool vertical;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    final statusText = done ? 'Done' : (active ? 'Running' : 'Pending');
    final icon = done
        ? Icons.check_circle
        : (active ? Icons.pending : Icons.radio_button_unchecked);
    final color = (done || active)
        ? cs.primary
        : cs.onSurface.withValues(alpha: 0.45);

    Widget iconWidget = Icon(icon, size: 18, color: color);
    if (done && !disableAnim) {
      iconWidget = TweenAnimationBuilder<double>(
        tween: Tween(begin: 0.6, end: 1.0),
        duration: const Duration(milliseconds: 360),
        curve: Curves.elasticOut,
        builder: (_, s, child) => Transform.scale(scale: s, child: child),
        child: iconWidget,
      );
    }

    final boxDecor = BoxDecoration(
      color: (done || active)
          ? cs.primary.withValues(alpha: active ? 0.16 : 0.10)
          : cs.onSurface.withValues(alpha: 0.04),
      borderRadius: BorderRadius.circular(14),
      border: Border.all(
        color: active
            ? cs.primary.withValues(alpha: 0.55)
            : cs.onSurface.withValues(alpha: 0.10),
      ),
      boxShadow: active
          ? [BoxShadow(color: cs.primary.withValues(alpha: 0.25), blurRadius: 12)]
          : null,
    );

    if (vertical) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: boxDecor,
        child: Row(
          children: [
            iconWidget,
            const SizedBox(width: 10),
            Expanded(
              child: Text(title, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
            ),
            Text(statusText, style: TextStyle(fontSize: 12, color: color)),
          ],
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 6),
      decoration: boxDecor,
      child: Column(
        children: [
          iconWidget,
          const SizedBox(height: 4),
          Text(
            title,
            textAlign: TextAlign.center,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
          ),
          Text(statusText, style: TextStyle(fontSize: 10, color: color)),
        ],
      ),
    );
  }
}
