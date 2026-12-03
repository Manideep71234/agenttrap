import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import '../theme.dart';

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

  Color _statusColor(String status) {
    if (status == 'VERIFIED') return AgentTrapTheme.primary;
    if (status == 'FAILED' || status == 'CANCELLED') return AgentTrapTheme.error;
    return AgentTrapTheme.primary;
  }

  @override
  Widget build(BuildContext context) {
    final st = ref.watch(factoryProvider);
    final notifier = ref.read(factoryProvider.notifier);
    final report = st.report;
    final isRunning = st.activeJobId != null;
    final disableAnim = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    final animDur = disableAnim ? Duration.zero : const Duration(milliseconds: 200);
    final textTheme = Theme.of(context).textTheme;

    const steps = [
      'AST SCAN',
      'TRAP SYNTHESIS',
      'HARBOR EMIT',
      '5-GATE VERIFY',
    ];

    final tasks = report?.tasks ?? [];
    final g1Rate = _pct(tasks, (v) => v.gate1NopReward == 0.0);
    final g2Rate = _pct(tasks, (v) => v.gate2OracleReward == 1.0);
    final g3Rate = _pct(tasks, (v) => v.gate3AllZero);
    final g4Rate = _pct(tasks, (v) => v.gate4DiversityPassed);
    final g5Rate = _pct(tasks, (v) => v.gate5FlakinessPassed);
    final mutRate =
        report != null ? '${(report.avgMutationKillRate * 100).round()}%' : '0%';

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
                  Text('Pipeline Launcher', style: textTheme.titleMedium),
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Chip(
                        visualDensity: VisualDensity.compact,
                        avatar: Icon(
                          isRunning ? Icons.sync : Icons.verified_outlined,
                          size: 16,
                          color: _statusColor(st.statusLabel),
                        ),
                        label: Text(st.statusLabel),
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
              Card(
                child: Padding(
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
                            style: textTheme.titleMedium?.copyWith(color: AgentTrapTheme.primary),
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
                      SizedBox(
                        height: 52,
                        child: FilledButton.icon(
                          onPressed: isRunning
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
                      if (isRunning) ...[
                        const SizedBox(height: 8),
                        SizedBox(
                          height: 48,
                          child: OutlinedButton.icon(
                            onPressed: notifier.cancelRun,
                            icon: const Icon(Icons.stop),
                            label: const Text('Cancel'),
                          ),
                        ),
                      ],
                      const SizedBox(height: 12),
                      const Divider(),
                      const SizedBox(height: 12),
                      _buildActionButtons(context, ref, isRunning, veryNarrow),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 20),
              Text('Pipeline Progress', style: textTheme.titleMedium),
              const SizedBox(height: 8),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: wide
                      ? Row(
                          children: List.generate(steps.length, (i) {
                            return Expanded(
                              child: Padding(
                                padding: EdgeInsets.only(right: i < 3 ? 8 : 0),
                                child: _StepTile(
                                  title: steps[i],
                                  done: st.activeStep > i,
                                  active: st.activeStep == i && isRunning,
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
                                active: st.activeStep == i && isRunning,
                                vertical: true,
                              ),
                            );
                          }),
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
                    ('Accepted', '${report?.accepted ?? 0}/${report?.totalTasks ?? 0}', Icons.task_alt),
                    ('Mutation Kill', mutRate, Icons.bug_report_outlined),
                    ('G1 Nop Fail', g1Rate, Icons.block),
                    ('G2 Oracle Pass', g2Rate, Icons.verified),
                    ('G3 Shortcut Kill', g3Rate, Icons.security),
                    ('G4 Diversity', g4Rate, Icons.diversity_3),
                    ('G5 Flakiness OK', g5Rate, Icons.repeat),
                    (
                      'Synthesis failed: ${report?.synthesisFailed ?? 0} · Gate rejected: ${report?.rejected ?? 0}',
                      '${(report?.synthesisFailed ?? 0) + (report?.rejected ?? 0)}',
                      Icons.warning_amber_rounded,
                    ),
                  ];
                  final (label, val, icon) = items[idx];
                  return _kpiCard(context, label, val, icon);
                },
              ),
              const SizedBox(height: 20),
              Text('Execution Log', style: textTheme.titleMedium),
              const SizedBox(height: 8),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Container(
                    width: double.infinity,
                    constraints: const BoxConstraints(minHeight: 80, maxHeight: 200),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: SingleChildScrollView(
                      child: SelectableText(
                        st.logs.isEmpty ? 'No active run yet.' : st.logs.join('\n'),
                        style: const TextStyle(fontFamily: 'monospace', fontSize: 12, height: 1.4),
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
    bool isRunning,
    bool stacked,
  ) {
    final notifier = ref.read(factoryProvider.notifier);
    final analyzeBtn = SizedBox(
      height: 48,
      child: FilledButton.tonalIcon(
        onPressed: isRunning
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
    );
    final buildBtn = SizedBox(
      height: 48,
      child: FilledButton.tonalIcon(
        onPressed: isRunning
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

  String _pct(List<dynamic> tasks, bool Function(dynamic v) pred) {
    final withVal = tasks.where((t) => t.validation != null).toList();
    if (withVal.isEmpty) return '0%';
    final ok = withVal.where((t) => pred(t.validation)).length;
    return '${((ok / withVal.length) * 100).round()}%';
  }

  Widget _kpiCard(BuildContext context, String label, String value, IconData icon) {
    final tt = Theme.of(context).textTheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            CircleAvatar(
              radius: 16,
              backgroundColor: AgentTrapTheme.container,
              child: Icon(icon, size: 18, color: AgentTrapTheme.primary),
            ),
            Text(
              value,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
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
    final statusText = done ? 'Done' : (active ? 'Running' : 'Pending');
    final icon = done
        ? Icons.check_circle
        : (active ? Icons.pending : Icons.radio_button_unchecked);
    final color = (done || active)
        ? AgentTrapTheme.primary
        : AgentTrapTheme.text.withValues(alpha: 0.45);

    if (vertical) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(
          color: done ? AgentTrapTheme.container : Colors.white,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Row(
          children: [
            Icon(icon, size: 18, color: color),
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
      decoration: BoxDecoration(
        color: done ? AgentTrapTheme.container : Colors.white,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        children: [
          Icon(icon, size: 18, color: color),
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
