import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'api_client.dart';
import 'models.dart';

class ConnectionSettings {
  const ConnectionSettings({
    this.baseUrl = 'http://127.0.0.1:8000',
    this.token = '',
  });

  final String baseUrl;
  final String token;

  ConnectionSettings copyWith({String? baseUrl, String? token}) {
    return ConnectionSettings(
      baseUrl: baseUrl ?? this.baseUrl,
      token: token ?? this.token,
    );
  }
}

class SettingsNotifier extends Notifier<ConnectionSettings> {
  static const _urlKey = 'agenttrap_backend_url';
  static const _tokenKey = 'agenttrap_bearer_token';
  final _storage = const FlutterSecureStorage();

  @override
  ConnectionSettings build() {
    _load();
    return const ConnectionSettings();
  }

  Future<void> _load() async {
    try {
      final url = await _storage.read(key: _urlKey);
      final tok = await _storage.read(key: _tokenKey);
      state = state.copyWith(
        baseUrl: (url != null && url.isNotEmpty) ? url : state.baseUrl,
        token: tok ?? state.token,
      );
    } catch (_) {
      // Ignore secure storage unavailability in headless widget tests.
    }
  }

  Future<void> update(String baseUrl, String token) async {
    state = ConnectionSettings(baseUrl: baseUrl.trim(), token: token.trim());
    try {
      await _storage.write(key: _urlKey, value: state.baseUrl);
      await _storage.write(key: _tokenKey, value: state.token);
    } catch (_) {}
  }
}

final settingsProvider =
    NotifierProvider<SettingsNotifier, ConnectionSettings>(SettingsNotifier.new);

final apiClientProvider = Provider<AgentTrapApi>((ref) {
  final settings = ref.watch(settingsProvider);
  return DioAgentTrapApi(baseUrl: settings.baseUrl, token: settings.token);
});

class FactoryState {
  const FactoryState({
    this.health,
    this.backendError,
    this.report,
    this.loading = false,
    this.offlineMode = false,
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

  @override
  FactoryState build() {
    ref.onDispose(() => _sub?.cancel());
    Future.microtask(refreshAll);
    return const FactoryState();
  }

  AgentTrapApi get _api => ref.read(apiClientProvider);

  Future<void> refreshAll() async {
    state = state.copyWith(loading: true, clearBackendError: true);
    try {
      final h = await _api.getHealth();
      final r = await _api.getTasks();
      state = state.copyWith(health: h, report: r, loading: false);
    } catch (e) {
      state = state.copyWith(
        loading: false,
        backendError: 'Backend unreachable: $e',
      );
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

  Future<void> launchRun({
    required String repoUrl,
    String? commit,
    required int count,
  }) async {
    await _sub?.cancel();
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
        (ev) {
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
            state = state.copyWith(
              statusLabel: st,
              activeStep: st == 'VERIFIED' ? 4 : state.activeStep,
              clearJobId: true,
            );
            refreshAll();
          }
        },
        onError: (Object err) {
          state = state.copyWith(
            statusLabel: 'FAILED',
            clearJobId: true,
            logs: [...state.logs, 'Stream error: $err'],
          );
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
    state = state.copyWith(
      statusLabel: 'CANCELLED',
      clearJobId: true,
      logs: [...state.logs, 'Cancelled job $jid'],
    );
  }
}

final factoryProvider =
    NotifierProvider<FactoryNotifier, FactoryState>(FactoryNotifier.new);
