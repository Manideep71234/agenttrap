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

  @override
  Widget build(BuildContext context) {
    final st = ref.watch(factoryProvider);
    final notifier = ref.read(factoryProvider.notifier);
    final report = st.report;
    final isRunning = st.activeJobId != null;

    final steps = const [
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
    final mutRate = report != null
        ? '${(report.avgMutationKillRate * 100).round()}%'
        : '0%';

    return RefreshIndicator(
      onRefresh: notifier.refreshAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Pipeline Launcher',
                        style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                      ),
                      Chip(
                        avatar: Icon(
                          isRunning ? Icons.sync : Icons.verified_outlined,
                          size: 16,
                          color: AgentTrapTheme.primary,
                        ),
                        label: Text(st.statusLabel),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  SegmentedButton<bool>(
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
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 6,
                    children: [
                      ActionChip(
                        label: const Text('itsdangerous'),
                        onPressed: () {
                          _repoCtrl.text = 'https://github.com/pallets/itsdangerous.git';
                          _commitCtrl.text = '672971d66a2ef9f85151e53283113f33d642dabd';
                        },
                      ),
                      ActionChip(
                        label: const Text('typer'),
                        onPressed: () {
                          _repoCtrl.text = 'https://github.com/fastapi/typer.git';
                          _commitCtrl.text = '';
                        },
                      ),
                      ActionChip(
                        avatar: const Icon(Icons.copy, size: 16),
                        label: const Text('Copy CLI'),
                        onPressed: () {
                          final cmd =
                              'uv run agenttrap analyze && uv run agenttrap generate --count ${_count.round()} --resume && uv run agenttrap validate --resume && uv run agenttrap build && uv run agenttrap report';
                          Clipboard.setData(ClipboardData(text: cmd));
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('Copied equivalent CLI pipeline')),
                          );
                        },
                      ),
                      ActionChip(
                        avatar: const Icon(Icons.copy, size: 16),
                        label: const Text('Copy Analyze CLI'),
                        onPressed: () {
                          Clipboard.setData(
                            const ClipboardData(text: 'uv run agenttrap analyze'),
                          );
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('Copied: uv run agenttrap analyze')),
                          );
                        },
                      ),
                      ActionChip(
                        avatar: const Icon(Icons.copy, size: 16),
                        label: const Text('Copy Build CLI'),
                        onPressed: () {
                          Clipboard.setData(
                            const ClipboardData(text: 'uv run agenttrap build'),
                          );
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('Copied: uv run agenttrap build')),
                          );
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _repoCtrl,
                    decoration: const InputDecoration(
                      labelText: 'GitHub Repository URL',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: _commitCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Base Commit (7-40 hex, optional)',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Text('Tasks: ${_count.round()}'),
                      Expanded(
                        child: Slider(
                          value: _count,
                          min: 1,
                          max: 20,
                          divisions: 19,
                          label: '${_count.round()}',
                          onChanged: (v) => setState(() => _count = v),
                        ),
                      ),
                    ],
                  ),
                  Row(
                    children: [
                      Expanded(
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
                        const SizedBox(width: 8),
                        OutlinedButton.icon(
                          onPressed: notifier.cancelRun,
                          icon: const Icon(Icons.stop),
                          label: const Text('Cancel'),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: isRunning
                              ? null
                              : () async {
                                  final res = await ref.read(apiClientProvider).analyzeRepo();
                                  if (context.mounted) {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(
                                        content: Text(
                                          'Analyzed: ${res['modules']} modules, '
                                          '${res['pass_to_pass']} pass_to_pass',
                                        ),
                                      ),
                                    );
                                  }
                                },
                          icon: const Icon(Icons.search),
                          label: const Text('Analyze'),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: isRunning
                              ? null
                              : () async {
                                  final res = await ref.read(apiClientProvider).buildDataset();
                                  await notifier.refreshAll();
                                  if (context.mounted) {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(
                                        content: Text('Built dataset/: ${res['exported']} tasks'),
                                      ),
                                    );
                                  }
                                },
                          icon: const Icon(Icons.inventory_2_outlined),
                          label: const Text('Build'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  Row(
                    children: List.generate(steps.length, (i) {
                      final done = st.activeStep > i;
                      final active = st.activeStep == i && isRunning;
                      return Expanded(
                        child: Container(
                          margin: EdgeInsets.only(right: i < 3 ? 6 : 0),
                          padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 4),
                          decoration: BoxDecoration(
                            color: done
                                ? AgentTrapTheme.container
                                : (active ? AgentTrapTheme.accent.withValues(alpha: 0.35) : Colors.white),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(
                              color: (done || active)
                                  ? AgentTrapTheme.primary
                                  : AgentTrapTheme.accent.withValues(alpha: 0.5),
                            ),
                          ),
                          child: Column(
                            children: [
                              Icon(
                                done
                                    ? Icons.check_circle
                                    : (active ? Icons.pending : Icons.circle_outlined),
                                size: 16,
                                color: AgentTrapTheme.primary,
                              ),
                              const SizedBox(height: 4),
                              Text(
                                steps[i],
                                textAlign: TextAlign.center,
                                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w600),
                              ),
                            ],
                          ),
                        ),
                      );
                    }),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              _kpiCard('Accepted', '${report?.accepted ?? 0}/${report?.totalTasks ?? 0}', Icons.task_alt),
              _kpiCard('Mutation Kill', mutRate, Icons.bug_report_outlined),
              _kpiCard('G1 Nop Fail', g1Rate, Icons.block),
              _kpiCard('G2 Oracle Pass', g2Rate, Icons.verified),
              _kpiCard('G3 Shortcut Kill', g3Rate, Icons.security),
              _kpiCard('G4 Diversity', g4Rate, Icons.diversity_3),
              _kpiCard('G5 Flakiness OK', g5Rate, Icons.repeat),
              _kpiCard('Rejected', '${report?.rejected ?? 0}', Icons.warning_amber_rounded),
            ],
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Live Execution Log', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Container(
                    width: double.infinity,
                    constraints: const BoxConstraints(minHeight: 80, maxHeight: 200),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AgentTrapTheme.accent.withValues(alpha: 0.5)),
                    ),
                    child: SingleChildScrollView(
                      child: SelectableText(
                        st.logs.isEmpty ? 'No active run yet.' : st.logs.join('\n'),
                        style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  String _pct(List<dynamic> tasks, bool Function(dynamic v) pred) {
    final withVal = tasks.where((t) => t.validation != null).toList();
    if (withVal.isEmpty) return '0%';
    final ok = withVal.where((t) => pred(t.validation)).length;
    return '${((ok / withVal.length) * 100).round()}%';
  }

  Widget _kpiCard(String label, String value, IconData icon) {
    return SizedBox(
      width: 165,
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              Icon(icon, color: AgentTrapTheme.primary),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(label, style: const TextStyle(fontSize: 11)),
                    Text(
                      value,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
