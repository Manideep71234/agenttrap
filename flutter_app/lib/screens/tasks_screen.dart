import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_highlight/flutter_highlight.dart';
import 'package:flutter_highlight/themes/github.dart';
import 'package:flutter_markdown/flutter_markdown.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models.dart';
import '../providers.dart';
import '../theme.dart';

class TasksScreen extends ConsumerWidget {
  const TasksScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final st = ref.watch(factoryProvider);
    final notifier = ref.read(factoryProvider.notifier);
    final tasks = st.report?.tasks ?? [];
    final categories = tasks.map((t) => t.trapCategory).toSet().toList()..sort();

    final filtered = tasks.where((t) {
      final catOk = st.categoryFilter.isEmpty || t.trapCategory == st.categoryFilter;
      final stOk = st.statusFilter.isEmpty || t.status == st.statusFilter;
      return catOk && stOk;
    }).toList();

    return LayoutBuilder(
      builder: (context, constraints) {
        final pad = constraints.maxWidth >= 600 ? 24.0 : 16.0;
        return RefreshIndicator(
          onRefresh: notifier.refreshAll,
          child: ListView(
            padding: EdgeInsets.all(pad),
            children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              FilterChip(
                label: const Text('All Categories'),
                selected: st.categoryFilter.isEmpty,
                onSelected: (_) => notifier.setCategoryFilter(''),
              ),
              ...categories.map(
                (c) => FilterChip(
                  label: Text(c),
                  selected: st.categoryFilter == c,
                  onSelected: (_) =>
                      notifier.setCategoryFilter(st.categoryFilter == c ? '' : c),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            children: [
              FilterChip(
                label: const Text('All Statuses'),
                selected: st.statusFilter.isEmpty,
                onSelected: (_) => notifier.setStatusFilter(''),
              ),
              FilterChip(
                label: const Text('Validated'),
                selected: st.statusFilter == 'validated',
                onSelected: (_) => notifier.setStatusFilter(
                  st.statusFilter == 'validated' ? '' : 'validated',
                ),
              ),
              FilterChip(
                label: const Text('Rejected'),
                selected: st.statusFilter == 'rejected',
                onSelected: (_) => notifier.setStatusFilter(
                  st.statusFilter == 'rejected' ? '' : 'rejected',
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (filtered.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Text('No tasks match the current filter. Run a job or pull to refresh.'),
              ),
            )
          else
            ...filtered.map((t) => _TaskCard(task: t)),
        ],
      ),
        );
      },
    );
  }
}

class _TaskCard extends ConsumerWidget {
  const _TaskCard({required this.task});
  final TaskSummary task;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final v = task.validation;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => _openInspector(context, ref, task),
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      task.taskId,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.bold, fontFamily: 'monospace'),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Chip(
                      visualDensity: VisualDensity.compact,
                      label: Text(task.trapCategory, overflow: TextOverflow.ellipsis),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                '${task.functionName} (${task.difficulty})',
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 4,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  _gateIcon('G1', v?.gate1NopReward == 0.0),
                  _gateIcon('G2', v?.gate2OracleReward == 1.0),
                  _gateIcon('G3', v?.gate3AllZero ?? false),
                  _gateIcon('G4', v?.gate4DiversityPassed ?? false),
                  _gateIcon('G5', v?.gate5FlakinessPassed ?? false),
                  if (v != null) Text('Mut ${(v.mutationKillRate * 100).round()}%'),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _gateIcon(String label, bool passed) {
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            passed ? Icons.check_circle : Icons.cancel,
            size: 16,
            color: passed ? AgentTrapTheme.primary : Colors.red.shade700,
          ),
          const SizedBox(width: 2),
          Text(label, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }

  void _openInspector(BuildContext context, WidgetRef ref, TaskSummary task) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.85,
        maxChildSize: 0.96,
        minChildSize: 0.5,
        builder: (ctx, scrollCtrl) => _TaskInspectorSheet(
          taskId: task.taskId,
          scrollController: scrollCtrl,
        ),
      ),
    );
  }
}

class _TaskInspectorSheet extends ConsumerStatefulWidget {
  const _TaskInspectorSheet({
    required this.taskId,
    required this.scrollController,
  });

  final String taskId;
  final ScrollController scrollController;

  @override
  ConsumerState<_TaskInspectorSheet> createState() => _TaskInspectorSheetState();
}

class _TaskInspectorSheetState extends ConsumerState<_TaskInspectorSheet> {
  TaskDetail? _detail;
  String? _error;
  bool _revalidating = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final d = await ref.read(apiClientProvider).getTaskDetail(widget.taskId);
      if (mounted) setState(() => _detail = d);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }

  Future<void> _revalidate() async {
    setState(() => _revalidating = true);
    try {
      final res = await ref.read(apiClientProvider).revalidateTask(widget.taskId);
      await _load();
      await ref.read(factoryProvider.notifier).refreshAll();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Revalidated ${widget.taskId}: accepted=${res['accepted']}')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Revalidation failed: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _revalidating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 4,
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  widget.taskId,
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                ),
                FilledButton.icon(
                  onPressed: _revalidating ? null : _revalidate,
                  icon: const Icon(Icons.refresh),
                  label: Text(_revalidating ? 'Running...' : 'Re-run 5 Gates'),
                ),
              ],
            ),
          ),
          const TabBar(
            tabs: [
              Tab(text: 'Instruction'),
              Tab(text: 'solve.sh'),
              Tab(text: 'Tests L1/2/3'),
              Tab(text: 'Logs'),
            ],
          ),
          Expanded(
            child: _error != null
                ? Center(child: Text('Error: $_error'))
                : _detail == null
                    ? const Center(child: CircularProgressIndicator())
                    : TabBarView(
                        children: [
                          Markdown(
                            controller: widget.scrollController,
                            data: _detail!.instructionMd,
                          ),
                          SingleChildScrollView(
                            controller: widget.scrollController,
                            padding: const EdgeInsets.all(12),
                            child: HighlightView(
                              _detail!.solveSh,
                              language: 'bash',
                              theme: githubTheme,
                              padding: const EdgeInsets.all(12),
                            ),
                          ),
                          SingleChildScrollView(
                            controller: widget.scrollController,
                            padding: const EdgeInsets.all(12),
                            child: SelectableText(
                              '=== LAYER 1: PUBLIC ===\n${_detail!.layer1PublicPy}\n'
                              '=== LAYER 2: HIDDEN HYPOTHESIS ===\n${_detail!.layer2HiddenPy}\n'
                              '=== LAYER 3: INTEGRITY GUARD ===\n${_detail!.layer3GuardPy}',
                              style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                            ),
                          ),
                          SingleChildScrollView(
                            controller: widget.scrollController,
                            padding: const EdgeInsets.all(12),
                            child: SelectableText(
                              const JsonEncoder.withIndent('  ').convert(_detail!.validation),
                              style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                            ),
                          ),
                        ],
                      ),
          ),
        ],
      ),
    );
  }
}
