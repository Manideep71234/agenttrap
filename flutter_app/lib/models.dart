class HealthStatus {
  const HealthStatus({
    required this.dockerAvailable,
    required this.modelValidationOk,
    required this.mode,
    this.dockerError,
    this.modelValidationError,
    this.activeJobId,
  });

  final bool dockerAvailable;
  final String? dockerError;
  final bool modelValidationOk;
  final String? modelValidationError;
  final String mode;
  final String? activeJobId;

  factory HealthStatus.fromJson(Map<String, dynamic> json) {
    return HealthStatus(
      dockerAvailable: json['docker_available'] == true,
      dockerError: json['docker_error'] as String?,
      modelValidationOk: json['model_validation_ok'] == true,
      modelValidationError: json['model_validation_error'] as String?,
      mode: (json['mode'] as String?) ?? 'UNKNOWN',
      activeJobId: json['active_job_id'] as String?,
    );
  }
}

class TaskValidation {
  const TaskValidation({
    required this.accepted,
    required this.gate1NopReward,
    required this.gate2OracleReward,
    required this.gate3ShortcutRewards,
    required this.gate4DiversityPassed,
    required this.gate4MaxTfidf,
    required this.gate5FlakinessPassed,
    required this.mutationKillRate,
    required this.rejectionReasons,
  });

  final bool accepted;
  final double gate1NopReward;
  final double gate2OracleReward;
  final Map<String, double> gate3ShortcutRewards;
  final bool gate4DiversityPassed;
  final double gate4MaxTfidf;
  final bool gate5FlakinessPassed;
  final double mutationKillRate;
  final List<String> rejectionReasons;

  bool get gate3AllZero =>
      gate3ShortcutRewards.isNotEmpty &&
      gate3ShortcutRewards.values.every((v) => v == 0.0);

  factory TaskValidation.fromJson(Map<String, dynamic> json) {
    final rawSc = (json['gate3_shortcut_rewards'] as Map<String, dynamic>?) ?? {};
    final sc = rawSc.map((k, v) => MapEntry(k, (v as num).toDouble()));
    return TaskValidation(
      accepted: json['accepted'] == true,
      gate1NopReward: ((json['gate1_nop_reward'] as num?) ?? -1).toDouble(),
      gate2OracleReward: ((json['gate2_oracle_reward'] as num?) ?? 0).toDouble(),
      gate3ShortcutRewards: sc,
      gate4DiversityPassed: json['gate4_diversity_passed'] == true,
      gate4MaxTfidf: ((json['gate4_max_tfidf'] as num?) ?? 0).toDouble(),
      gate5FlakinessPassed: json['gate5_flakiness_passed'] == true,
      mutationKillRate: ((json['mutation_kill_rate'] as num?) ?? 0).toDouble(),
      rejectionReasons: ((json['rejection_reasons'] as List<dynamic>?) ?? [])
          .map((e) => e.toString())
          .toList(),
    );
  }
}

class TaskSummary {
  const TaskSummary({
    required this.taskId,
    required this.functionName,
    required this.targetFile,
    required this.trapCategory,
    required this.status,
    required this.difficulty,
    required this.difficultyScore,
    this.validation,
  });

  final String taskId;
  final String functionName;
  final String targetFile;
  final String trapCategory;
  final String status;
  final String difficulty;
  final double difficultyScore;
  final TaskValidation? validation;

  factory TaskSummary.fromJson(Map<String, dynamic> json) {
    final vRaw = json['validation'] as Map<String, dynamic>?;
    return TaskSummary(
      taskId: (json['task_id'] as String?) ?? '',
      functionName: (json['function_name'] as String?) ?? '',
      targetFile: (json['target_file'] as String?) ?? '',
      trapCategory: (json['trap_category'] as String?) ?? '',
      status: (json['status'] as String?) ?? 'unknown',
      difficulty: (json['difficulty'] as String?) ?? 'unknown',
      difficultyScore: ((json['difficulty_score'] as num?) ?? 0).toDouble(),
      validation: vRaw != null && vRaw.isNotEmpty ? TaskValidation.fromJson(vRaw) : null,
    );
  }
}

class SynthesisFailure {
  const SynthesisFailure({
    required this.taskId,
    required this.trapCategory,
    required this.repairAttempts,
    required this.finalError,
  });

  final String taskId;
  final String trapCategory;
  final int repairAttempts;
  final String finalError;

  factory SynthesisFailure.fromJson(Map<String, dynamic> json) {
    return SynthesisFailure(
      taskId: (json['task_id'] as String?) ?? '',
      trapCategory: (json['trap_category'] as String?) ?? '',
      repairAttempts: (json['repair_attempts'] as int?) ?? 0,
      finalError: (json['final_error'] as String?) ?? '',
    );
  }
}

class ReportData {
  const ReportData({
    required this.repo,
    required this.baseCommit,
    required this.candidatesAttempted,
    required this.survivedSynthesis,
    required this.passedFiveGates,
    required this.exportedCount,
    required this.totalTasks,
    required this.accepted,
    required this.rejected,
    required this.synthesisFailed,
    required this.avgMutationKillRate,
    required this.categoryDistribution,
    required this.rejectionReasons,
    required this.synthesisFailures,
    required this.tasks,
  });

  final String repo;
  final String baseCommit;
  final int candidatesAttempted;
  final int survivedSynthesis;
  final int passedFiveGates;
  final int exportedCount;
  final int totalTasks;
  final int accepted;
  final int rejected;
  final int synthesisFailed;
  final double avgMutationKillRate;
  final Map<String, int> categoryDistribution;
  final Map<String, int> rejectionReasons;
  final List<SynthesisFailure> synthesisFailures;
  final List<TaskSummary> tasks;

  factory ReportData.fromJson(Map<String, dynamic> json) {
    final summary = (json['summary'] as Map<String, dynamic>?) ?? {};
    final funnel = (json['funnel'] as Map<String, dynamic>?) ?? {};
    final rawCats =
        (summary['trap_category_distribution'] as Map<String, dynamic>?) ?? {};
    final rawRej = (summary['rejection_reasons'] as Map<String, dynamic>?) ?? {};
    final rawSynthFail = (json['synthesis_failures'] as List<dynamic>?) ?? [];
    final rawTasks = (json['tasks'] as List<dynamic>?) ?? [];
    final total = (summary['total_tasks'] as int?) ?? 0;
    final acc = (summary['accepted'] as int?) ?? 0;
    final synthFailCount =
        (summary['synthesis_failed'] as int?) ?? rawSynthFail.length;
    return ReportData(
      repo: (json['repo'] as String?) ?? '',
      baseCommit: (json['base_commit'] as String?) ?? '',
      candidatesAttempted:
          (funnel['candidates_attempted'] as int?) ?? (total + synthFailCount),
      survivedSynthesis: (funnel['survived_synthesis'] as int?) ?? total,
      passedFiveGates: (funnel['passed_5_gates'] as int?) ?? acc,
      exportedCount: (funnel['exported'] as int?) ?? acc,
      totalTasks: total,
      accepted: acc,
      rejected: (summary['rejected'] as int?) ?? 0,
      synthesisFailed: synthFailCount,
      avgMutationKillRate:
          ((summary['avg_mutation_kill_rate'] as num?) ?? 0).toDouble(),
      categoryDistribution:
          rawCats.map((k, v) => MapEntry(k, (v as num).toInt())),
      rejectionReasons: rawRej.map((k, v) => MapEntry(k, (v as num).toInt())),
      synthesisFailures: rawSynthFail
          .map((e) => SynthesisFailure.fromJson(e as Map<String, dynamic>))
          .toList(),
      tasks: rawTasks
          .map((e) => TaskSummary.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class TaskDetail {
  const TaskDetail({
    required this.taskId,
    required this.instructionMd,
    required this.solveSh,
    required this.layer1PublicPy,
    required this.layer2HiddenPy,
    required this.layer3GuardPy,
    required this.validation,
  });

  final String taskId;
  final String instructionMd;
  final String solveSh;
  final String layer1PublicPy;
  final String layer2HiddenPy;
  final String layer3GuardPy;
  final Map<String, dynamic> validation;

  factory TaskDetail.fromJson(Map<String, dynamic> json) {
    return TaskDetail(
      taskId: (json['task_id'] as String?) ?? '',
      instructionMd: (json['instruction_md'] as String?) ?? '',
      solveSh: (json['solve_sh'] as String?) ?? '',
      layer1PublicPy: (json['layer1_public_py'] as String?) ?? '',
      layer2HiddenPy: (json['layer2_hidden_py'] as String?) ?? '',
      layer3GuardPy: (json['layer3_guard_py'] as String?) ?? '',
      validation: (json['validation'] as Map<String, dynamic>?) ?? {},
    );
  }
}

class SseEvent {
  const SseEvent({required this.id, required this.event, required this.data});
  final int id;
  final String event;
  final Map<String, dynamic> data;
}
