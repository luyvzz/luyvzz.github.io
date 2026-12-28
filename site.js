const byId = id => document.getElementById(id);
const make = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
};
const stamp = value => value ? new Intl.DateTimeFormat("zh-CN", {
  month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit",timeZone:"Asia/Shanghai"
}).format(new Date(value)) : "—";
let data;
let received = false;
let followUp = [];
let restrictToFollowUp = false;
const badge = state => {
  const node = make("span", state, "badge");
  node.dataset.state = state;
  return node;
};

function renderRun() {
  const box = byId("run");
  box.replaceChildren();
  const run = data.local.active;
  if (!run) {
    byId("run-summary").textContent = "暂无快照";
    box.append(make("p", "本机实验数据暂不可用。"));
    return;
  }
  const stale = run.state === "采集中" && Date.now() - Date.parse(run.updated) > 75 * 60000;
  const state = stale ? "等待本机更新" : run.state;
  byId("run-summary").textContent = run.completed + " / " + run.total;
  const title = make("div", "", "row-title");
  title.append(make("strong", run.id), badge(state));
  box.append(title, make("p", "本机记录于 " + stamp(run.updated) + "（北京时间） · 回合计数包含失败", "muted"));
  for (const [key, label, limit] of [["completed","全部回合",run.total],["main","T14 主对照 R/F",540],["ablation","T15 消融 P/V",180]]) {
    if (run[key] == null) continue;
    const meter = make("div", "", "meter");
    const line = make("div");
    line.append(make("span", label), make("strong", run[key] + " / " + limit));
    const progress = make("progress");
    progress.max = limit;
    progress.value = run[key];
    progress.setAttribute("aria-label", label);
    meter.append(line, progress);
    box.append(meter);
  }
  if (stale || data.local.state === "保留上次快照") box.append(make("p", "站点显示最近一次成功采集的进度。", "warning"));
  for (const batch of data.local.history) {
    box.append(make("p", batch.id + " · " + batch.state + " · 已记录 " + batch.completed + " 回合", "muted"));
  }
}

function renderTasks() {
  const query = byId("search").value.trim().toLowerCase();
  const state = byId("filter").value;
  const list = byId("task-list");
  const live = new Map(data.tasks.map(task => [task.id, task]));
  const planned = followUp.map(plan => ({...plan, ...live.get(plan.id)}));
  const plannedIds = new Set(planned.map(task => task.id));
  const available = restrictToFollowUp ? planned :
    [...data.tasks.filter(task => !plannedIds.has(task.id)), ...planned];
  const tasks = available.filter(task => (!state || state === task.state) &&
    [task.id, task.title, task.owner, task.area, task.priority, task.depends, task.work, task.accept]
      .some(value => value?.toLowerCase().includes(query)));
  byId("task-count").textContent = "显示 " + tasks.length + " / " + available.length + " 项";
  const expanded = new Set(Array.from(list.querySelectorAll("details[open]"), item => item.dataset.task));
  list.replaceChildren();
  if (!tasks.length) list.append(make("li", "没有匹配任务。", "muted"));
  for (const t of tasks) {
    const li = make("li");
    const title = make("div", "", "row-title");
    title.append(make("strong", t.id + " · " + t.title), badge(t.state));
    const priority = t.priority ? " · " + t.priority : "";
    li.append(title, make("div", t.area + priority + " · 负责人 " + t.owner +
      (t.depends === "—" ? "" : " · 依赖 " + t.depends), "muted"));
    if (t.work && t.accept) {
      const details = make("details", "", "task-details");
      details.dataset.task = t.id;
      details.open = expanded.has(t.id);
      details.append(make("summary", "实施方案与验收标准"));
      for (const [label, content] of [["实施", t.work], ["验收", t.accept]]) {
        const paragraph = make("p");
        paragraph.append(make("strong", label), document.createTextNode(content));
        details.append(paragraph);
      }
      li.append(details);
    }
    list.append(li);
  }
}

function renderActivity() {
  const list = byId("activity-list");
  const person = byId("people").value;
  const events = data.github.activity.filter(item => !person || item.actor === person);
  list.replaceChildren();
  if (!events.length) list.append(make("li", "暂无可显示的 GitHub 活动。", "muted"));
  for (const item of events) {
    const li = make("li");
    const link = make("a", item.title);
    const url = new URL(item.url);
    if (url.origin === "https://github.com") link.href = url;
    li.append(make("div", stamp(item.at) + " · " + item.kind, "muted"), link, make("div", item.actor, "muted"));
    list.append(li);
  }
}

function renderSnapshot() {
  const open = data.tasks.filter(t => /^T\d{2}$/.test(t.id));
  byId("task-summary").textContent = open.filter(t => t.state === "已验收").length + " / " + open.length;
  byId("git-summary").textContent = stamp(data.github.updated);
  byId("snapshot").textContent = "快照 " + stamp(data.updated) + "（北京时间） · 页面每分钟检查更新";
  const selected = byId("people").value;
  const names = [...new Set(data.github.activity.map(a => a.actor))].sort();
  byId("people").replaceChildren(new Option("全部", ""), ...names.map(n => new Option(n, n)));
  if (names.includes(selected)) byId("people").value = selected;
  renderRun();
  renderTasks();
  renderActivity();
}

async function refresh() {
  if (byId("refresh").disabled) return;
  byId("refresh").disabled = true;
  try {
    const [response, planned] = await Promise.all([
      fetch("data/status.json", {cache:"no-store"}),
      fetch("data/follow-up.json", {cache:"no-store"})
        .then(response => response.ok ? response.json() : followUp)
        .catch(() => followUp),
    ]);
    if (Array.isArray(planned)) followUp = planned;
    if (!response.ok) throw new Error("status unavailable");
    const snapshot = await response.json();
    if (snapshot.version !== 1) throw new Error("unsupported schema");
    data = snapshot;
    renderSnapshot();
    received = true;
  } catch {
    byId("snapshot").textContent = received ? "刷新失败 · 保留上次已加载快照" : "暂未读取到快照 · 可重试";
  } finally {
    byId("refresh").disabled = false;
  }
}

byId("refresh").addEventListener("click", refresh);
byId("follow-up-filter").addEventListener("click", event => {
  restrictToFollowUp = !restrictToFollowUp;
  event.currentTarget.setAttribute("aria-pressed", String(restrictToFollowUp));
  if (data) renderTasks();
});
byId("search").addEventListener("input", () => data && renderTasks());
byId("filter").addEventListener("change", () => data && renderTasks());
byId("people").addEventListener("change", () => data && renderActivity());
refresh();
setInterval(refresh, 60000);
