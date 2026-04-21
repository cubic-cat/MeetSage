const FINAL_TASK_STATUSES = new Set(["COMPLETED", "FAILED", "INVALID"]);

export const ACTIVE_RUNTIME_STATUSES = new Set(["starting", "running", "finalizing"]);

export function emptyRuntime() {
  return {
    status: "idle",
    taskId: null,
    taskStatus: null,
    title: "实时会议",
    startedAt: null,
    finishedAt: null,
    error: null,
    outputDir: null,
    completedTaskId: null,
    partialSentence: null,
    finalSentences: [],
  };
}

export function normalizeRuntime(runtime) {
  return {
    ...emptyRuntime(),
    ...(runtime || {}),
    finalSentences: Array.isArray(runtime?.finalSentences) ? runtime.finalSentences : [],
  };
}

export function isRuntimeActive(status) {
  return ACTIVE_RUNTIME_STATUSES.has(status);
}

export function canStopRuntime(status) {
  return status === "starting" || status === "running";
}

export function runtimeStatusLabel(status) {
  if (status === "starting") return "正在启动";
  if (status === "running") return "录音中";
  if (status === "finalizing") return "结果整理中";
  if (status === "completed") return "已完成";
  if (status === "error") return "异常";
  return "未开始";
}

export function liveSubtitle(runtime) {
  if (runtime.status === "running" && runtime.taskId) {
    return `TaskId ${runtime.taskId} · 麦克风实时采集中`;
  }
  if (runtime.status === "finalizing") {
    return "录音已结束，正在整理会议结果";
  }
  if (runtime.status === "error") {
    return "本地实时会话发生异常";
  }
  return "等待开始新的实时会议";
}

export function taskStatusLabel(taskStatus) {
  if (taskStatus === "COMPLETED") return "已结束";
  if (taskStatus === "FAILED") return "失败";
  if (taskStatus === "INVALID") return "无效";
  if (taskStatus === "ONGOING") return "进行中";
  return taskStatus || "未知";
}

export function taskStatusClass(taskStatus) {
  if (taskStatus === "COMPLETED") return "status-completed";
  if (taskStatus === "FAILED" || taskStatus === "INVALID") return "status-failed";
  if (taskStatus === "ONGOING") return "status-active";
  return "status-unknown";
}

export function isTaskActive(taskStatus) {
  if (!taskStatus) return false;
  return !FINAL_TASK_STATUSES.has(taskStatus);
}
