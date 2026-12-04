import 'dart:async';
import 'dart:typed_data';

import 'package:agenttrap_app/api_client.dart';
import 'package:agenttrap_app/main.dart';
import 'package:agenttrap_app/models.dart';
import 'package:agenttrap_app/providers.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

class MockAgentTrapApi implements AgentTrapApi {
  @override
  Future<HealthStatus> getHealth() async {
    return const HealthStatus(
      dockerAvailable: true,
      modelValidationOk: true,
      mode: 'LIVE',
    );
  }

  @override
  Future<Map<String, dynamic>> startRun({
    required String repoUrl,
    String? commit,
    required int count,
    required bool offlineDemo,
  }) async {
    return {
      'job_id': 'job123',
      'status': 'RUNNING',
      'mode': offlineDemo ? 'OFFLINE DEMO (replayed fixtures)' : 'LIVE',
    };
  }

  @override
  Stream<SseEvent> streamJob(String jobId, {int? lastEventId}) async* {
    yield const SseEvent(
      id: 1,
      event: 'step',
      data: {'step': 0, 'label': 'AST SCAN', 'message': 'Scanning seams'},
    );
    yield const SseEvent(
      id: 2,
      event: 'done',
      data: {'status': 'VERIFIED'},
    );
  }

  @override
  Future<Map<String, dynamic>> pollJobEvents(String jobId, {int after = 0}) async {
    return {'job_id': jobId, 'status': 'VERIFIED', 'events': [], 'next_after': after};
  }

  @override
  Future<void> cancelJob(String jobId) async {}

  @override
  Future<Map<String, dynamic>> analyzeRepo() async {
    return {'modules': 8, 'pass_to_pass': 297, 'flaky_dropped': 0};
  }

  @override
  Future<Map<String, dynamic>> buildDataset() async {
    return {'exported': 1, 'output_dir': 'dataset', 'harbor_checked': false};
  }

  @override
  Future<ReportData> getTasks() async {
    return ReportData(
      repo: 'itsdangerous',
      baseCommit: '672971d66a2e',
      candidatesAttempted: 1,
      survivedSynthesis: 1,
      passedFiveGates: 1,
      exportedCount: 1,
      totalTasks: 1,
      accepted: 1,
      rejected: 0,
      synthesisFailed: 0,
      avgMutationKillRate: 1.0,
      categoryDistribution: const {'Boundary/Overflow': 1},
      rejectionReasons: const {},
      synthesisFailures: const [],
      tasks: [
        TaskSummary(
          taskId: 'fixture_001',
          functionName: 'bounded_b64_encode',
          targetFile: 'src/itsdangerous/encoding.py',
          trapCategory: 'Boundary/Overflow',
          status: 'validated',
          difficulty: 'medium',
          difficultyScore: 80.0,
          validation: const TaskValidation(
            accepted: true,
            gate1NopReward: 0.0,
            gate2OracleReward: 1.0,
            gate3ShortcutRewards: {'shortcut_a_hardcode': 0.0},
            gate4DiversityPassed: true,
            gate4MaxTfidf: 0.1,
            gate5FlakinessPassed: true,
            mutationKillRate: 1.0,
            rejectionReasons: [],
          ),
        ),
      ],
    );
  }

  @override
  Future<TaskDetail> getTaskDetail(String taskId) async {
    return const TaskDetail(
      taskId: 'fixture_001',
      instructionMd: '# Implement `bounded_b64_encode`',
      solveSh: '#!/usr/bin/env bash\necho ok\n',
      layer1PublicPy: 'def test_pub(): assert True',
      layer2HiddenPy: 'def test_hid(): assert True',
      layer3GuardPy: 'def main(): return 0',
      validation: {'accepted': true, 'mutation_kill_rate': 1.0},
    );
  }

  @override
  Future<Map<String, dynamic>> revalidateTask(String taskId) async {
    return {'accepted': true};
  }

  @override
  Future<Uint8List> exportZip() async => Uint8List.fromList([80, 75, 5, 6]);

  @override
  Future<List<Map<String, dynamic>>> getReplayEvents() async => const [];
}

class MockFailingHealthApi extends MockAgentTrapApi {
  @override
  Future<HealthStatus> getHealth() async => throw Exception('offline');
}

class MockStaticJsonApi extends MockAgentTrapApi {
  @override
  Future<HealthStatus> getHealth() async => const HealthStatus(
        dockerAvailable: false,
        modelValidationOk: false,
        mode: 'STATIC',
      );

  @override
  Future<List<Map<String, dynamic>>> getReplayEvents() async => const [
        {
          'event': 'step',
          'data': {'step': 0, 'label': 'AST SCAN', 'message': '[REPLAY] Scanning seams...'},
        },
        {
          'event': 'done',
          'data': {'status': 'VERIFIED', 'mode': 'STATIC REPLAY'},
        },
      ];
}

void main() {
  testWidgets('AgentTrap app renders Run, Tasks, Inspector, Report, and Frost toggle',
      (WidgetTester tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          apiClientProvider.overrideWithValue(MockAgentTrapApi()),
        ],
        child: const AgentTrapApp(),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pump(const Duration(milliseconds: 700));

    expect(find.text('AgentTrap Factory'), findsOneWidget);
    expect(find.text('Pipeline Launcher'), findsOneWidget);
    await tester.drag(find.byType(ListView), const Offset(0, -550));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pump(const Duration(milliseconds: 700));
    expect(find.text('1/1'), findsOneWidget);
    await tester.drag(find.byType(ListView), const Offset(0, 550));
    await tester.pump(const Duration(milliseconds: 300));

    // Toggle Frost light theme in Settings
    await tester.tap(find.byIcon(Icons.settings_outlined));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('Aurora Night (Dark Glass)'), findsOneWidget);
    await tester.tap(find.text('Aurora Night (Dark Glass)'));
    await tester.pump(const Duration(milliseconds: 300));
    Navigator.of(tester.element(find.text('Aurora Night (Dark Glass)'))).pop();
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));

    // Switch to Offline mode and launch
    await tester.tap(find.text('Offline'));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.text('Replay Offline Demo'));
    await tester.pump(const Duration(milliseconds: 400));
    await tester.drag(find.byType(ListView), const Offset(0, -900));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.textContaining('Scanning seams'), findsOneWidget);

    // Navigate to Tasks tab and open inspector
    await tester.tap(find.text('Tasks'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('fixture_001'), findsOneWidget);
    expect(find.byIcon(Icons.check_circle), findsWidgets);

    await tester.tap(find.text('fixture_001'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('Re-run 5 Gates'), findsOneWidget);
    await tester.tap(find.text('Tests L1/2/3'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.textContaining('LAYER 2: HIDDEN HYPOTHESIS'), findsOneWidget);

    // Close bottom sheet and navigate to Report
    Navigator.of(tester.element(find.text('Re-run 5 Gates'))).pop();
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    await tester.tap(find.text('Report'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('Validation Report'), findsOneWidget);
    expect(find.text('Export ZIP'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  for (final width in [360.0, 412.0, 768.0, 1280.0]) {
    testWidgets('No horizontal overflow at ${width.toInt()}px', (WidgetTester tester) async {
      tester.view.physicalSize = Size(width, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            apiClientProvider.overrideWithValue(MockAgentTrapApi()),
          ],
          child: const AgentTrapApp(),
        ),
      );
      await tester.pump(const Duration(milliseconds: 700));
      await tester.pump(const Duration(milliseconds: 700));
      expect(tester.takeException(), isNull);

      await tester.tap(find.text('Tasks'));
      await tester.pump(const Duration(milliseconds: 400));
      expect(tester.takeException(), isNull);

      await tester.tap(find.text('Report'));
      await tester.pump(const Duration(milliseconds: 400));
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('Static demo fallback activates when /api/health fails and replays events',
      (WidgetTester tester) async {
    tester.view.physicalSize = const Size(1280, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          apiClientProvider.overrideWithValue(MockFailingHealthApi()),
          staticApiProvider.overrideWithValue(MockStaticJsonApi()),
        ],
        child: const AgentTrapApp(),
      ),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pump(const Duration(milliseconds: 700));

    expect(find.text('STATIC DEMO'), findsOneWidget);
    expect(
      find.textContaining('Static demo: replayed results from a real run'),
      findsOneWidget,
    );
    expect(find.text('Replay demo (replayed)'), findsOneWidget);

    await tester.tap(find.text('Replay demo (replayed)'));
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('REPLAYED'), findsOneWidget);
  });
}
