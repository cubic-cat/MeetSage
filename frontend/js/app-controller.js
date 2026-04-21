import { POLL_MS } from "./constants.js";
import {
  ensureMeetingLoaded,
  fetchRuntimeState,
  loadManifest,
  reconcileMeetingCache,
  startRuntime,
  stopRuntime,
} from "./data.js";
import { getElements } from "./dom.js";
import { emptyRuntime, isRuntimeActive, normalizeRuntime } from "./status.js";
import { renderAll, renderHistoryList, renderWorkspace, renderWorkspaceError } from "./render.js?v=20260421-5";

const HISTORY_META_STORAGE_KEY = "meetsage-history-meta";

const state = {
  manifest: [],
  meetingCache: new Map(),
  historyMeta: {},
  selectedId: null,
  search: "",
  filter: "all",
  view: "welcome",
  loadingId: null,
  detailTab: "full",
  runtime: emptyRuntime(),
  runtimeReachable: true,
  pollTimer: null,
  handledCompletedTaskId: null,
  openHistoryMenuId: null,
};

const actions = {
  archiveMeeting,
  changeDetailTab,
  closeHistoryMenu,
  refresh: refreshCurrentView,
  selectMeeting,
  showNewMeeting,
  showWelcome,
  startMeeting,
  stopMeeting,
  toggleHistoryMenu,
};

const context = { state, el: null, actions };

export async function bootstrap() {
  context.el = getElements();
  state.historyMeta = loadHistoryMeta();
  bindEvents();
  await refreshManifest();
  await syncRuntimeState(true);
  renderAll(context);
  startPolling();
}

function bindEvents() {
  const { el } = context;

  el.refreshButton.addEventListener("click", () => {
    closeHistoryMenu();
    void actions.refresh();
  });

  el.searchInput.addEventListener("input", (event) => {
    state.search = event.target.value.trim().toLowerCase();
    renderHistoryList(context);
  });

  el.newMeetingButton.addEventListener("click", () => {
    closeHistoryMenu();
    showNewMeeting();
  });

  document.querySelectorAll(".filter-chip").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll(".filter-chip").forEach((chip) => chip.classList.remove("active"));
      button.classList.add("active");
      state.filter = button.dataset.filter || "all";
      closeHistoryMenu();
      renderHistoryList(context);
    });
  });

  document.addEventListener("click", (event) => {
    if (event.target.closest(".history-item-actions")) {
      return;
    }
    closeHistoryMenu();
  });
}

function startPolling() {
  if (state.pollTimer) {
    window.clearInterval(state.pollTimer);
  }
  state.pollTimer = window.setInterval(() => {
    void syncRuntimeState(false);
  }, POLL_MS);
}

async function syncRuntimeState(navigate) {
  try {
    const nextRuntime = normalizeRuntime(await fetchRuntimeState());
    state.runtime = nextRuntime;
    state.runtimeReachable = true;
  } catch (error) {
    console.error("syncRuntimeState failed:", error);
    state.runtimeReachable = false;
    if (state.view === "create" || state.view === "live") {
      renderWorkspace(context);
    }
    return;
  }

  if (navigate && isRuntimeActive(state.runtime.status)) {
    state.view = "live";
  }

  const completedId = state.runtime.completedTaskId;
  if (completedId && state.handledCompletedTaskId !== completedId) {
    state.handledCompletedTaskId = completedId;
    await refreshManifest();
    state.selectedId = completedId;
    state.loadingId = completedId;
    state.view = "detail";
    renderAll(context);
    await ensureMeetingLoaded(state, completedId);
    state.loadingId = null;
    renderAll(context);
    return;
  }

  if (state.view === "live" || state.loadingId) {
    renderWorkspace(context);
  }
}

async function refreshManifest() {
  const manifest = await loadManifest();
  reconcileMeetingCache(state, manifest);
  state.manifest = manifest;

  if (state.selectedId && !manifest.some((item) => item.taskId === state.selectedId)) {
    state.selectedId = null;
    state.loadingId = null;
    if (state.view === "detail") {
      state.view = "welcome";
    }
  }
}

async function refreshCurrentView() {
  await refreshManifest();

  if (state.selectedId && state.view === "detail") {
    state.loadingId = state.selectedId;
    renderAll(context);
    await ensureMeetingLoaded(state, state.selectedId);
    state.loadingId = null;
  }

  renderAll(context);
}

function showNewMeeting() {
  state.selectedId = null;
  state.view = isRuntimeActive(state.runtime.status) ? "live" : "create";
  closeHistoryMenu();
  renderAll(context);
}

function showWelcome() {
  state.selectedId = null;
  state.loadingId = null;
  state.view = "welcome";
  closeHistoryMenu();
  renderAll(context);
}

async function selectMeeting(taskId) {
  state.selectedId = taskId;
  state.view = "detail";
  state.detailTab = "full";
  state.loadingId = taskId;
  closeHistoryMenu();
  renderAll(context);
  await ensureMeetingLoaded(state, taskId);
  state.loadingId = null;
  renderAll(context);
}

function changeDetailTab(tab) {
  state.detailTab = tab || "full";
  renderWorkspace(context);
}

function toggleHistoryMenu(taskId) {
  state.openHistoryMenuId = state.openHistoryMenuId === taskId ? null : taskId;
  renderHistoryList(context);
}

function closeHistoryMenu() {
  if (state.openHistoryMenuId === null) {
    return;
  }
  state.openHistoryMenuId = null;
  renderHistoryList(context);
}

function archiveMeeting(taskId, archived) {
  state.historyMeta = {
    ...state.historyMeta,
    [taskId]: {
      ...(state.historyMeta[taskId] || {}),
      archived,
    },
  };
  saveHistoryMeta(state.historyMeta);
  state.openHistoryMenuId = null;

  if (archived && state.filter !== "archived" && state.selectedId === taskId && state.view === "detail") {
    state.selectedId = null;
    state.view = "welcome";
  }

  renderAll(context);
}

async function startMeeting() {
  try {
    await startRuntime({});
    await syncRuntimeState(true);
    state.view = "live";
    renderAll(context);
  } catch (error) {
    window.alert(`开始会议失败：${error.message}`);
  }
}

async function stopMeeting() {
  try {
    const snapshot = await stopRuntime();
    state.runtime = normalizeRuntime(snapshot);
    state.selectedId = state.runtime.taskId || state.selectedId;
    state.loadingId = state.selectedId;
    state.view = "detail";
    renderAll(context);
  } catch (error) {
    window.alert(`结束会议失败：${error.message}`);
  }
}

function loadHistoryMeta() {
  if (typeof localStorage === "undefined") {
    return {};
  }
  try {
    return JSON.parse(localStorage.getItem(HISTORY_META_STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

function saveHistoryMeta(historyMeta) {
  if (typeof localStorage === "undefined") {
    return;
  }
  localStorage.setItem(HISTORY_META_STORAGE_KEY, JSON.stringify(historyMeta));
}

if (typeof window !== "undefined") {
  window.addEventListener("error", (event) => {
    console.error(event.error || event.message);
    if (context.el) {
      renderWorkspaceError(context, "前端初始化失败，请检查本地服务和数据文件。");
    }
  });
}
