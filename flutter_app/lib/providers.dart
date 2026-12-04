import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api_client.dart';
import 'models.dart';

String defaultBackendUrl() {
  if (kIsWeb && (Uri.base.scheme == 'http' || Uri.base.scheme == 'https')) {
    return Uri.base.origin;
  }
  return 'http://127.0.0.1:8000';
}

class ConnectionSettings {
  ConnectionSettings({
    String? baseUrl,
    this.token = '',
    this.isDarkTheme = true,
  }) : baseUrl = baseUrl ?? defaultBackendUrl();

  final String baseUrl;
  final String token;
  final bool isDarkTheme;

  ConnectionSettings copyWith({
    String? baseUrl,
    String? token,
    bool? isDarkTheme,
  }) {
    return ConnectionSettings(
      baseUrl: baseUrl ?? this.baseUrl,
      token: token ?? this.token,
      isDarkTheme: isDarkTheme ?? this.isDarkTheme,
    );
  }
}

class SettingsNotifier extends Notifier<ConnectionSettings> {
  @override
  ConnectionSettings build() => ConnectionSettings();

  void update(String baseUrl, String token, {bool? isDarkTheme}) {
    state = ConnectionSettings(
      baseUrl: baseUrl.trim(),
      token: token.trim(),
      isDarkTheme: isDarkTheme ?? state.isDarkTheme,
    );
  }

  void setDarkTheme(bool isDark) {
    state = state.copyWith(isDarkTheme: isDark);
  }
}

final settingsProvider =
    NotifierProvider<SettingsNotifier, ConnectionSettings>(SettingsNotifier.new);

const bool kStaticDemoEnv = bool.fromEnvironment('STATIC_DEMO', defaultValue: false);

final apiClientProvider = Provider<AgentTrapApi>((ref) {
  final settings = ref.watch(settingsProvider);
  return DioAgentTrapApi(baseUrl: settings.baseUrl, token: settings.token);
});

final staticApiProvider = Provider<AgentTrapApi>((ref) => StaticAgentTrapApi());

final effectiveApiProvider = Provider<AgentTrapApi>((ref) {
  final isStatic = ref.watch(factoryProvider.select((s) => s.isStaticDemo));
  return isStatic ? ref.watch(staticApiProvider) : ref.watch(apiClientProvider);
});

class FactoryState {
  const FactoryState({
    this.health,
    this.backendError,
    this.report,
    this.loading = false,
    this.offlineMode = false,
    this.isStaticDemo = kStaticDemoEnv,
    this.isReplaying = false,
    this.statusLabel = 'READY',
    this.activeStep = 0,
    this.activeJobId,
    this.logs = const [],
    this.categoryFilter = '',
    this.statusFilter = '',
  });

  final HealthStatus? health;
  final String? backendError;
  final ReportData? report;
  final bool loading;
  final bool offlineMode;
  final bool isStaticDemo;
  final bool isReplaying;
  final String statusLabel;
  final int activeStep;
  final String? activeJobId;
  final List<String> logs;
  final String categoryFilter;
  final String statusFilter;

  FactoryState copyWith({
    HealthStatus? health,
    String? backendError,
    bool clearBackendError = false,
    ReportData? report,
    bool? loading,
    bool? offlineMode,
    bool? isStaticDemo,
    bool? isReplaying,
    String? statusLabel,
    int? activeStep,
    String? activeJobId,
    bool clearJobId = false,
    List<String>? logs,
    String? categoryFilter,
    String? statusFilter,
  }) {
    return FactoryState(
      health: health ?? this.health,
      backendError: clearBackendError ? null : (backendError ?? this.backendError),
      report: report ?? this.report,
      loading: loading ?? this.loading,
      offlineMode: offlineMode ?? this.offlineMode,
      isStaticDemo: isStaticDemo ?? this.isStaticDemo,
      isReplaying: isReplaying ?? this.isReplaying,
      statusLabel: statusLabel ?? this.statusLabel,
      activeStep: activeStep ?? this.activeStep,
      activeJobId: clearJobId ? null : (activeJobId ?? this.activeJobId),
      logs: logs ?? this.logs,
      categoryFilter: categoryFilter ?? this.categoryFilter,
      statusFilter: statusFilter ?? this.statusFilter,
    );
  }
}

class FactoryNotifier extends Notifier<FactoryState> {
  StreamSubscription<SseEvent>? _sub;
  Timer? _pollTimer;
  int _lastEventId = 0;
  int _replayGen = 0;

  @override
  FactoryState build() {
    ref.onDispose(() {
      _replayGen++;
      _sub?.cancel();
      _pollTimer?.cancel();
    });
    Future.microtask(refreshAll);
    return const FactoryState();
  }

  AgentTrapApi get _api => ref.read(apiClientProvider);
  AgentTrapApi get _staticApi => ref.read(staticApiProvider);

  Future<void> refreshAll() async {
    state = state.copyWith(loading: true, clearBackendError: true);
    if (kStaticDemoEnv) {
      await _loadStaticFallback(null);
      return;
    }
    try {
      final h = await _api.getHealth();
      final r = await _api.getTasks();
      state = state.copyWith(
        health: h,
        report: r,
        loading: false,
        isStaticDemo: false,
      );
    } catch (e) {
      await _loadStaticFallback(e);
    }
  }

  Future<void> _loadStaticFallback(Object? originalErr) async {
    try {
      final h = await _staticApi.getHealth();
      final r = await _staticApi.getTasks();
      state = state.copyWith(
        health: h,
        report: r,
        loading: false,
        isStaticDemo: true,
        clearBackendError: true,
      );
    } catch (_) {
      state = state.copyWith(
        loading: false,
        backendError: 'Backend unreachable: $originalErr',
      );
    }
  }

  Future<void> replayStaticDemo() async {
    if (state.isReplaying) return;
    final gen = ++_replayGen;
    state = state.copyWith(
      isReplaying: true,
      statusLabel: 'REPLAYING',
      activeStep: 0,
      logs: ['[REPLAY] Loading replayed run events...'],
    );
    try {
      final events = await _staticApi.getReplayEvents();
      for (final ev in events) {
        if (!ref.mounted || gen != _replayGen) return;
        await Future<void>.delayed(const Duration(milliseconds: 280));
        if (!ref.mounted || gen != _replayGen) return;
        final kind = (ev['event'] as String?) ?? 'log';
        final data = (ev['data'] as Map<String, dynamic>?) ?? {};
        if (kind == 'step') {
          final step = (data['step'] as int?) ?? 0;
          final label = data['label'] ?? '';
          final msg = data['message'] ?? '';
          state = state.copyWith(
            activeStep: step,
            logs: [...state.logs, '[$label] $msg'],
          );
        } else if (kind == 'log') {
          state = state.copyWith(
            logs: [...state.logs, '${data['message'] ?? ''}'],
          );
        } else if (kind == 'done') {
          state = state.copyWith(
            statusLabel: 'REPLAYED',
            activeStep: 4,
            isReplaying: false,
          );
          return;
        }
      }
      if (ref.mounted && gen == _replayGen) {
        state = state.copyWith(statusLabel: 'REPLAYED', activeStep: 4, isReplaying: false);
      }
    } catch (e) {
      if (ref.mounted && gen == _replayGen) {
        state = state.copyWith(
          isReplaying: false,
          statusLabel: 'READY',
          logs: [...state.logs, 'Replay error: $e'],
        );
      }
    }
  }

  void setOfflineMode(bool offline) {
    state = state.copyWith(offlineMode: offline);
  }

  void setCategoryFilter(String cat) {
    state = state.copyWith(categoryFilter: cat);
  }

  void setStatusFilter(String st) {
    state = state.copyWith(statusFilter: st);
  }

  void _handleEvent(SseEvent ev) {
    if (ev.id > _lastEventId) {
      _lastEventId = ev.id;
    }
    if (ev.event == 'step') {
      final step = (ev.data['step'] as int?) ?? 0;
      final label = ev.data['label'] ?? '';
      final msg = ev.data['message'] ?? '';
      state = state.copyWith(
        activeStep: step,
        logs: [...state.logs, '[$label] $msg'],
      );
    } else if (ev.event == 'log') {
      state = state.copyWith(
        logs: [...state.logs, '${ev.data['message'] ?? ''}'],
      );
    } else if (ev.event == 'error') {
      state = state.copyWith(
        logs: [...state.logs, 'ERROR: ${ev.data['message'] ?? ''}'],
      );
    } else if (ev.event == 'done') {
      final st = (ev.data['status'] as String?) ?? 'VERIFIED';
      _pollTimer?.cancel();
      state = state.copyWith(
        statusLabel: st,
        activeStep: st == 'VERIFIED' ? 4 : state.activeStep,
        clearJobId: true,
      );
      refreshAll();
    }
  }

  void _startPollingFallback(String jobId) {
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(const Duration(milliseconds: 500), (t) async {
      if (state.activeJobId != jobId) {
        t.cancel();
        return;
      }
      try {
        final data = await _api.pollJobEvents(jobId, after: _lastEventId);
        final rawEvents = (data['events'] as List<dynamic>?) ?? [];
        for (final item in rawEvents) {
          final m = item as Map<String, dynamic>;
          _handleEvent(
            SseEvent(
              id: (m['id'] as int?) ?? 0,
              event: (m['event'] as String?) ?? 'log',
              data: (m['data'] as Map<String, dynamic>?) ?? {},
            ),
          );
        }
        final st = data['status'] as String?;
        if (st != null && st != 'RUNNING' && state.activeJobId == jobId) {
          t.cancel();
          state = state.copyWith(
            statusLabel: st,
            activeStep: st == 'VERIFIED' ? 4 : state.activeStep,
            clearJobId: true,
          );
          refreshAll();
        }
      } catch (_) {}
    });
  }

  Future<void> launchRun({
    required String repoUrl,
    String? commit,
    required int count,
  }) async {
    await _sub?.cancel();
    _pollTimer?.cancel();
    _lastEventId = 0;
    state = state.copyWith(
      statusLabel: 'RUNNING',
      activeStep: 0,
      logs: ['Starting ${state.offlineMode ? "OFFLINE DEMO" : "LIVE"} run...'],
      clearBackendError: true,
    );
    try {
      final res = await _api.startRun(
        repoUrl: repoUrl,
        commit: commit,
        count: count,
        offlineDemo: state.offlineMode,
      );
      final jobId = res['job_id'] as String?;
      if (jobId == null) {
        state = state.copyWith(statusLabel: 'FAILED');
        return;
      }
      state = state.copyWith(activeJobId: jobId);
      _sub = _api.streamJob(jobId).listen(
        _handleEvent,
        onError: (_) {
          // Automatically fall back to cursor polling if SSE fails on web.
          if (state.activeJobId == jobId) {
            _startPollingFallback(jobId);
          }
        },
        onDone: () {
          if (state.activeJobId == jobId && state.statusLabel == 'RUNNING') {
            _startPollingFallback(jobId);
          }
        },
      );
    } catch (e) {
      state = state.copyWith(
        statusLabel: 'FAILED',
        clearJobId: true,
        backendError: 'Launch failed: $e',
      );
    }
  }

  Future<void> cancelRun() async {
    final jid = state.activeJobId;
    if (jid == null) return;
    await _api.cancelJob(jid);
    await _sub?.cancel();
    _pollTimer?.cancel();
    state = state.copyWith(
      statusLabel: 'CANCELLED',
      clearJobId: true,
      logs: [...state.logs, 'Cancelled job $jid'],
    );
  }
}

final factoryProvider =
    NotifierProvider<FactoryNotifier, FactoryState>(FactoryNotifier.new);
