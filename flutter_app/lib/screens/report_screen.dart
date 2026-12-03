import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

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
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Validation Report',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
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
                  FilledButton.icon(
                    onPressed: _exporting ? null : _exportZip,
                    icon: const Icon(Icons.download),
                    label: Text(_exporting ? 'Exporting...' : 'Export ZIP'),
                  ),
                ],
              ),
            ),
          ),
          if (report != null) ...[
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: SelectableText(
                  const JsonEncoder.withIndent('  ').convert({
                    'repo': report.repo,
                    'total': report.totalTasks,
                    'accepted': report.accepted,
                    'rejected': report.rejected,
                    'avg_mutation_kill_rate': report.avgMutationKillRate,
                  }),
                  style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
