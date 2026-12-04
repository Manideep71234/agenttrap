import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import '../widgets/glass.dart';

class ReportScreen extends ConsumerStatefulWidget {
  const ReportScreen({super.key});

  @override
  ConsumerState<ReportScreen> createState() => _ReportScreenState();
}

class _ReportScreenState extends ConsumerState<ReportScreen> {
  bool _exporting = false;

  Future<void> _exportZip() async {
    setState(() => _exporting = true);
    try {
      final bytes = await ref.read(apiClientProvider).exportZip();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Exported ${bytes.length} bytes (agenttrap-reports.zip)')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Export failed: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _exporting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final st = ref.watch(factoryProvider);
    final report = st.report;

    return RefreshIndicator(
      onRefresh: ref.read(factoryProvider.notifier).refreshAll,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          StaggeredEntrance(
            index: 0,
            child: GlassPanel(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Validation Report',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 8),
                  if (report == null)
                    const Text('No report loaded yet.')
                  else ...[
                    Text('Repository: ${report.repo} @ ${report.baseCommit}'),
                    const SizedBox(height: 4),
                    Text(
                      'Funnel: ${report.candidatesAttempted} attempted → '
                      '${report.survivedSynthesis} survived synthesis → '
                      '${report.passedFiveGates} passed 5 gates → '
                      '${report.exportedCount} exported',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                    Text(
                      'Synthesis failed: ${report.synthesisFailed} · '
                      'Gate rejected: ${report.rejected}',
                    ),
                    Text(
                      'Avg Mutation Kill Rate: ${(report.avgMutationKillRate * 100).toStringAsFixed(1)}%',
                    ),
                    if (report.synthesisFailures.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      const Text('Synthesis Failures:', style: TextStyle(fontWeight: FontWeight.w600)),
                      ...report.synthesisFailures.map(
                        (sf) => Text(
                          '• ${sf.taskId} (${sf.trapCategory}, ${sf.repairAttempts} retries): ${sf.finalError}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                    const SizedBox(height: 12),
                    const Text('Trap Categories:', style: TextStyle(fontWeight: FontWeight.w600)),
                    ...report.categoryDistribution.entries
                        .map((e) => Text('• ${e.key}: ${e.value}')),
                    if (report.rejectionReasons.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      const Text('Rejection Reasons:', style: TextStyle(fontWeight: FontWeight.w600)),
                      ...report.rejectionReasons.entries
                          .map((e) => Text('• ${e.key}: ${e.value}')),
                    ],
                  ],
                  const SizedBox(height: 14),
                  Tooltip(
                    message: st.isStaticDemo
                        ? 'Static demo: run locally with uv run agenttrap report'
                        : '',
                    child: MagneticTap(
                      child: FilledButton.icon(
                        onPressed: (_exporting || st.isStaticDemo) ? null : _exportZip,
                        icon: const Icon(Icons.download),
                        label: Text(_exporting ? 'Exporting...' : 'Export ZIP'),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          if (report != null) ...[
            const SizedBox(height: 12),
            StaggeredEntrance(
              index: 1,
              child: GlassPanel(
                padding: const EdgeInsets.all(16),
                child: Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: const Color(0xFF0A1A14).withValues(alpha: 0.92),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: SelectableText(
                    const JsonEncoder.withIndent('  ').convert({
                      'repo': report.repo,
                      'total': report.totalTasks,
                      'accepted': report.accepted,
                      'rejected': report.rejected,
                      'avg_mutation_kill_rate': report.avgMutationKillRate,
                    }),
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
          ],
        ],
      ),
    );
  }
}
