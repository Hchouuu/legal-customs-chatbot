const chatForm = document.getElementById("chatForm");
const questionInput = document.getElementById("question");
const messagesEl = document.getElementById("messages");
const docList = document.getElementById("docList");
const refreshDocs = document.getElementById("refreshDocs");
const clearBtn = document.getElementById("clearBtn");

let sessionId = sessionStorage.getItem("law_session_id");
if (!sessionId) {
  sessionId = crypto.randomUUID();
  sessionStorage.setItem("law_session_id", sessionId);
}

function addMessage(text, type = "bot", citations = []) {
  const wrap = document.createElement("div");
  wrap.className = `message ${type}`;
  const content = document.createElement("div");
  content.textContent = text;
  wrap.appendChild(content);

  if (citations.length > 0) {
    const citationWrap = document.createElement("div");
    citationWrap.className = "citation";
    citations.slice(0, 5).forEach((item) => {
      const row = document.createElement("div");
      let statusLabel = item.status;
      if (item.status === "active" && item.effective_to) {
        statusLabel = "còn hiệu lực";
      }
      if (item.status === "expired" && item.effective_to) {
        statusLabel = `hết hiệu lực đến ${item.effective_to}`;
      }
      if (item.status === "active" && !item.effective_to) {
        statusLabel = "còn hiệu lực";
      }
      if (!item.status && item.effective_to) {
        statusLabel = `đến ${item.effective_to}`;
      }
      row.textContent = `${item.section_label} - ${item.doc_code} (${statusLabel})`;
      citationWrap.appendChild(row);
    });
    wrap.appendChild(citationWrap);
  }

  messagesEl.appendChild(wrap);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function renderDocList(items) {
  docList.innerHTML = "";
  if (!items.length) {
    docList.innerHTML = "<p class='small'>Chưa có văn bản nào trong CSDL.</p>";
    return;
  }
  items.forEach((doc) => {
    const node = document.createElement("div");
    node.className = "doc-item";
    node.innerHTML = `<strong>${doc.doc_code}</strong><br><span class='small'>${doc.title}<br>Số lượng điều/khoản: ${doc.section_count} | Hiệu lực: ${doc.effective_from || "..."}</span>`;
    docList.appendChild(node);
  });
}

async function loadDocs() {
  try {
    const res = await fetch("/api/docs");
    const data = await res.json();
    renderDocList(data.items || []);
  } catch (err) {
    docList.innerHTML = `<p class='small'>Không đọc được danh mục: ${err.message}</p>`;
  }
}

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;

  addMessage(question, "user");
  questionInput.value = "";
  const waiting = document.createElement("div");
  waiting.className = "message bot";
  waiting.textContent = "Đang tra cứu...";
  messagesEl.appendChild(waiting);

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, session_id: sessionId }),
    });
    const data = await res.json();
    messagesEl.removeChild(waiting);
    addMessage(data.answer || "Không có phản hồi", "bot", data.citations || []);
  } catch (err) {
    messagesEl.removeChild(waiting);
    addMessage(`Lỗi kết nối: ${err.message}`, "bot");
  }
});

clearBtn.addEventListener("click", () => {
  messagesEl.innerHTML = "";
});

refreshDocs.addEventListener("click", async () => {
  await fetch("/api/admin/ingest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  await loadDocs();
});

loadDocs();
