const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
if (tg) tg.ready();

const initData = tg ? tg.initData || "" : "";
const tgUserId = tg && tg.initDataUnsafe && tg.initDataUnsafe.user ? tg.initDataUnsafe.user.id : 0;

function headers() {
  const h = { "Content-Type": "application/json" };
  if (initData) h["X-Telegram-Init-Data"] = initData;
  return h;
}

function userQuery() {
  return initData ? "" : `?user_id=${encodeURIComponent(tgUserId)}`;
}

// Tabs
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "progress") loadProgress();
    if (btn.dataset.tab === "history") loadHistory();
  });
});

async function loadProgress() {
  const res = await fetch(`/api/progress${userQuery()}`, { headers: headers() });
  const data = await res.json();
  const container = document.getElementById("progress-cards");
  container.innerHTML = "";
  for (const [sec, stats] of Object.entries(data.summary || {})) {
    const pct = stats.total ? `${Math.round((stats.correct / stats.total) * 100)}%` : "—";
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      <h3>${sec.toUpperCase()}</h3>
      <div>Попыток: <b>${stats.attempts}</b></div>
      <div>Верных: <b>${stats.correct} / ${stats.total}</b> (${pct})</div>
    `;
    container.appendChild(card);
  }
}

let exercisesCache = [];
async function loadExercises() {
  const sec = document.getElementById("section-select").value;
  const q = sec ? `?section=${encodeURIComponent(sec)}` : "";
  const res = await fetch(`/api/exercises${q}`, { headers: headers() });
  const data = await res.json();
  exercisesCache = data.exercises || [];
  const select = document.getElementById("exercise-select");
  select.innerHTML = "";
  exercisesCache.forEach((ex, i) => {
    const opt = document.createElement("option");
    opt.value = ex.exercise_id;
    opt.textContent = `[${ex.section}] ${ex.title}`;
    if (i === 0) opt.selected = true;
    select.appendChild(opt);
  });
  renderSelectedExercise();
}

function renderSelectedExercise() {
  const id = document.getElementById("exercise-select").value;
  const ex = exercisesCache.find((e) => e.exercise_id === id);
  const box = document.getElementById("exercise-content");
  if (!ex) {
    box.innerHTML = "<p class='muted'>Задания не найдены в датасете.</p>";
    return;
  }
  const qHtml = (ex.questions || [])
    .map((q) => `<li>${q.prompt}</li>`)
    .join("");
  box.innerHTML = `
    <h3>${ex.title}</h3>
    ${ex.instructions ? `<p class="muted">${ex.instructions}</p>` : ""}
    ${ex.content ? `<p>${ex.content.slice(0, 1200)}</p>` : ""}
    ${qHtml ? `<ol>${qHtml}</ol>` : "<p class='muted'>Нет ключей для автопроверки.</p>"}
  `;
}

document.getElementById("section-select").addEventListener("change", loadExercises);
document.getElementById("exercise-select").addEventListener("change", renderSelectedExercise);

document.getElementById("answers-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const exerciseId = document.getElementById("exercise-select").value;
  const lines = document.getElementById("answers-input").value
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean);
  const res = await fetch(`/api/submit${userQuery()}`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ user_id: tgUserId, exercise_id: exerciseId, answers: lines }),
  });
  const data = await res.json();
  const out = document.getElementById("check-result");
  out.classList.remove("hidden");
  if (!res.ok) {
    out.innerHTML = `<span class="badge-bad">${data.error || "Ошибка проверки"}</span>`;
    return;
  }
  const score = data.total !== null ? `${data.correct} / ${data.total}` : "Сохранено (без ключей)";
  const rows = (data.details || [])
    .map(
      (d) => `<div>#${d.number}: <span class="${d.is_correct ? "badge-ok" : "badge-bad"}">${
        d.is_correct ? "Верно" : "Неверно"
      }</span> — ваш: <code>${d.user_answer || "—"}</code>, ключ: <code>${(d.expected || []).join(" / ")}</code></div>`
    )
    .join("");
  out.innerHTML = `<h3>Результат: ${score}</h3>${rows || "<p class='muted'>Попытка записана в историю.</p>"}`;
});

async function loadHistory() {
  const res = await fetch(`/api/history${userQuery()}`, { headers: headers() });
  const data = await res.json();
  const list = document.getElementById("history-list");
  list.innerHTML = "";
  const items = data.items || [];
  if (!items.length) {
    list.innerHTML = "<div class='card muted'>История пока пуста.</div>";
    return;
  }
  for (const item of items) {
    const score = item.total !== null ? `${item.correct} / ${item.total}` : "Без ключей";
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      <div><b>[${item.section}] ${item.title}</b> — ${score}</div>
      <div class="muted">${item.created_at}</div>
    `;
    list.appendChild(card);
  }
}

loadProgress();
loadExercises();
