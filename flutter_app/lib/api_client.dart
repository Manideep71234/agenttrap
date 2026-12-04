import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

import 'models.dart';

abstract class AgentTrapApi {
  Future<HealthStatus> getHealth();
  Future<Map<String, dynamic>> startRun({
    required String repoUrl,
    String? commit,
    required int count,
    required bool offlineDemo,
  });
  Stream<SseEvent> streamJob(String jobId, {int? lastEventId});
  Future<Map<String, dynamic>> pollJobEvents(String jobId, {int after = 0});
  Future<void> cancelJob(String jobId);
  Future<Map<String, dynamic>> analyzeRepo();
  Future<Map<String, dynamic>> buildDataset();
  Future<ReportData> getTasks();
  Future<TaskDetail> getTaskDetail(String taskId);
  Future<Map<String, dynamic>> revalidateTask(String taskId);
  Future<Uint8List> exportZip();
  Future<List<Map<String, dynamic>>> getReplayEvents();
}

class DioAgentTrapApi implements AgentTrapApi {
  DioAgentTrapApi({required String baseUrl, String? token})
      : _dio = Dio(
          BaseOptions(
            baseUrl: baseUrl.replaceAll(RegExp(r'/+$'), ''),
            connectTimeout: const Duration(seconds: 8),
            receiveTimeout: const Duration(minutes: 10),
            headers: token != null && token.isNotEmpty
                ? {'Authorization': 'Bearer $token'}
                : null,
          ),
        );

  final Dio _dio;

  @override
  Future<HealthStatus> getHealth() async {
    final res = await _dio.get<Map<String, dynamic>>('/api/health');
    return HealthStatus.fromJson(res.data ?? {});
  }

  @override
  Future<Map<String, dynamic>> startRun({
    required String repoUrl,
    String? commit,
    required int count,
    required bool offlineDemo,
  }) async {
    final res = await _dio.post<Map<String, dynamic>>(
      '/api/run',
      data: {
        'repo_url': repoUrl,
        'commit': (commit != null && commit.trim().isNotEmpty) ? commit.trim() : null,
        'count': count,
        'offline_demo': offlineDemo,
      },
    );
    return res.data ?? {};
  }

  @override
  Stream<SseEvent> streamJob(String jobId, {int? lastEventId}) async* {
    final headers = <String, dynamic>{};
    if (lastEventId != null) {
      headers['Last-Event-ID'] = lastEventId.toString();
    }
    final res = await _dio.get<ResponseBody>(
      '/api/stream/$jobId',
      options: Options(responseType: ResponseType.stream, headers: headers),
    );
    final stream = res.data?.stream;
    if (stream == null) return;

    var buffer = '';
    await for (final chunk in stream) {
      buffer += utf8.decode(chunk, allowMalformed: true);
      while (buffer.contains('\n\n')) {
        final idx = buffer.indexOf('\n\n');
        final rawBlock = buffer.substring(0, idx);
        buffer = buffer.substring(idx + 2);
        var id = 0;
        var event = 'message';
        String? dataStr;
        for (final line in rawBlock.split('\n')) {
          if (line.startsWith(':')) continue;
          if (line.startsWith('id:')) {
            id = int.tryParse(line.substring(3).trim()) ?? 0;
          } else if (line.startsWith('event:')) {
            event = line.substring(6).trim();
          } else if (line.startsWith('data:')) {
            dataStr = line.substring(5).trim();
          }
        }
        if (dataStr != null && dataStr.isNotEmpty) {
          final parsed = jsonDecode(dataStr) as Map<String, dynamic>;
          yield SseEvent(id: id, event: event, data: parsed);
        }
      }
    }
  }

  @override
  Future<Map<String, dynamic>> pollJobEvents(String jobId, {int after = 0}) async {
    final res = await _dio.get<Map<String, dynamic>>(
      '/api/jobs/$jobId/events',
      queryParameters: {'after': after},
    );
    return res.data ?? {};
  }

  @override
  Future<void> cancelJob(String jobId) async {
    await _dio.post('/api/cancel/$jobId');
  }

  @override
  Future<Map<String, dynamic>> analyzeRepo() async {
    final res = await _dio.post<Map<String, dynamic>>('/api/analyze');
    return res.data ?? {};
  }

  @override
  Future<Map<String, dynamic>> buildDataset() async {
    final res = await _dio.post<Map<String, dynamic>>('/api/build');
    return res.data ?? {};
  }

  @override
  Future<ReportData> getTasks() async {
    final res = await _dio.get<Map<String, dynamic>>('/api/tasks');
    return ReportData.fromJson(res.data ?? {});
  }

  @override
  Future<TaskDetail> getTaskDetail(String taskId) async {
    final res = await _dio.get<Map<String, dynamic>>('/api/tasks/$taskId');
    return TaskDetail.fromJson(res.data ?? {});
  }

  @override
  Future<Map<String, dynamic>> revalidateTask(String taskId) async {
    final res =
        await _dio.post<Map<String, dynamic>>('/api/tasks/$taskId/revalidate');
    return res.data ?? {};
  }

  @override
  Future<Uint8List> exportZip() async {
    final res = await _dio.get<List<int>>(
      '/api/export',
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(res.data ?? []);
  }

  @override
  Future<List<Map<String, dynamic>>> getReplayEvents() async => const [];
}

/// Read-only static JSON API for GitHub Pages (relative `site_data/*.json` paths).
class StaticAgentTrapApi implements AgentTrapApi {
  StaticAgentTrapApi()
      : _dio = Dio(
          BaseOptions(
            connectTimeout: const Duration(seconds: 8),
            receiveTimeout: const Duration(seconds: 15),
          ),
        );

  final Dio _dio;

  @override
  Future<HealthStatus> getHealth() async => const HealthStatus(
        dockerAvailable: false,
        modelValidationOk: false,
        mode: 'STATIC',
      );

  @override
  Future<ReportData> getTasks() async {
    final res = await _dio.get<Map<String, dynamic>>('site_data/report.json');
    return ReportData.fromJson(res.data ?? {});
  }

  @override
  Future<TaskDetail> getTaskDetail(String taskId) async {
    final res = await _dio.get<Map<String, dynamic>>('site_data/tasks/$taskId.json');
    return TaskDetail.fromJson(res.data ?? {});
  }

  @override
  Future<List<Map<String, dynamic>>> getReplayEvents() async {
    final res = await _dio.get<List<dynamic>>('site_data/replay_events.json');
    return (res.data ?? []).whereType<Map<String, dynamic>>().toList();
  }

  @override
  Future<Map<String, dynamic>> startRun({
    required String repoUrl,
    String? commit,
    required int count,
    required bool offlineDemo,
  }) =>
      throw UnsupportedError('Unavailable in static demo');

  @override
  Stream<SseEvent> streamJob(String jobId, {int? lastEventId}) =>
      const Stream<SseEvent>.empty();

  @override
  Future<Map<String, dynamic>> pollJobEvents(String jobId, {int after = 0}) async => {};

  @override
  Future<void> cancelJob(String jobId) =>
      throw UnsupportedError('Unavailable in static demo');

  @override
  Future<Map<String, dynamic>> analyzeRepo() =>
      throw UnsupportedError('Unavailable in static demo');

  @override
  Future<Map<String, dynamic>> buildDataset() =>
      throw UnsupportedError('Unavailable in static demo');

  @override
  Future<Map<String, dynamic>> revalidateTask(String taskId) =>
      throw UnsupportedError('Unavailable in static demo');

  @override
  Future<Uint8List> exportZip() =>
      throw UnsupportedError('Unavailable in static demo');
}
