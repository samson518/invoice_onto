const messagesEl = document.getElementById("messages");
const inputEl = document.getElementById("msg-input");
const sendBtn = document.getElementById("send-btn");
const clearBtn = document.getElementById("clear-btn");

let streaming = false;
let chartCounter = 0;

(function setupMarked() {
  var chartCode = function (args) {
    var text, lang;
    if (typeof args === "object" && args !== null) {
      text = args.text || "";
      lang = (args.lang || "").trim().split(/\s+/)[0].toLowerCase();
    } else {
      text = args;
      lang = (arguments[1] || "").trim().split(/\s+/)[0].toLowerCase();
    }

    if (lang === "chart") {
      var chartId = "chart-" + ++chartCounter;
      var safeText = text.replace(/'/g, "&#39;");
      return '<div id="' + chartId + '" class="chart-container" data-chart=\'' + safeText + '\'></div>';
    }
    var escaped = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    return "<pre><code>" + escaped + "</code></pre>";
  };

  if (typeof marked.use === "function") {
    marked.use({ renderer: { code: chartCode }, breaks: true });
  } else {
    var renderer = new marked.Renderer();
    renderer.code = chartCode;
    marked.setOptions({ renderer: renderer, breaks: true });
  }
})();

function scrollToBottom() {
  requestAnimationFrame(() => {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  });
}

function removeWelcome() {
  const el = document.getElementById("welcome");
  if (el) el.remove();
}

function initCharts(container) {
  var charts = container.querySelectorAll(".chart-container");
  charts.forEach(function (el) {
    var rawData = el.getAttribute("data-chart");
    if (!rawData) {
      el.textContent = "图表数据为空";
      return;
    }
    try {
      var option = JSON.parse(rawData);
      if (el.offsetWidth === 0) el.style.width = "100%";
      if (el.offsetHeight === 0) el.style.height = "320px";
      var chart = echarts.init(el);
      chart.setOption(option);
      window.addEventListener("resize", function () {
        chart.resize();
      });
    } catch (e) {
      el.textContent = "图表渲染失败: " + e.message;
    }
  });
}

function preprocessForStreaming(rawText) {
  var completed = /```chart\s*\n[\s\S]*?\n```/g;
  var withoutCompleted = rawText.replace(completed, "");
  if (/```chart\s*\n?[\s\S]*$/.test(withoutCompleted)) {
    var start = rawText.lastIndexOf("```chart");
    if (start !== -1) {
      return rawText.substring(0, start) + "\n\n*图表生成中...*\n";
    }
  }
  return rawText;
}

function addUserMessage(content) {
  removeWelcome();
  const div = document.createElement("div");
  div.className = "msg user";
  div.innerHTML =
    '<div class="msg-label">你</div><div class="msg-bubble"></div>';
  div.querySelector(".msg-bubble").textContent = content;
  messagesEl.appendChild(div);
  scrollToBottom();
}

function createAiMessage() {
  removeWelcome();
  const div = document.createElement("div");
  div.className = "msg ai";
  div.innerHTML =
    '<div class="msg-label">AI</div><div class="msg-bubble"><div class="thinking"><span></span><span></span><span></span></div></div>';
  messagesEl.appendChild(div);
  scrollToBottom();
  return div.querySelector(".msg-bubble");
}

function appendToBubble(bubble, text) {
  const cursor = bubble.querySelector(".typing-cursor");
  if (cursor) cursor.remove();

  const thinking = bubble.querySelector(".thinking");
  if (thinking) thinking.remove();

  let rawSpan = bubble.querySelector(".raw-text");
  if (!rawSpan) {
    rawSpan = document.createElement("span");
    rawSpan.className = "raw-text";
    rawSpan.style.display = "none";
    bubble.appendChild(rawSpan);
  }
  rawSpan.textContent += text;

  let display = bubble.querySelector(".display-text");
  if (!display) {
    display = document.createElement("span");
    display.className = "display-text";
    bubble.appendChild(display);
  }
  display.innerHTML = marked.parse(preprocessForStreaming(rawSpan.textContent));

  const newCursor = document.createElement("span");
  newCursor.className = "typing-cursor";
  bubble.appendChild(newCursor);
  scrollToBottom();
}

function finalizeBubble(bubble) {
  const cursor = bubble.querySelector(".typing-cursor");
  if (cursor) cursor.remove();
  const thinking = bubble.querySelector(".thinking");
  if (thinking) thinking.remove();
  const raw = bubble.querySelector(".raw-text");
  const fullText = raw ? raw.textContent : "";
  if (raw) raw.remove();
  const display = bubble.querySelector(".display-text");
  if (display) {
    display.style.display = "";
    display.innerHTML = marked.parse(fullText);
    initCharts(display);
  }
}

function showError(bubble, error) {
  bubble.className = "msg-bubble error-bubble";
  bubble.textContent = "请求失败: " + error;
}

async function sendMessage() {
  const text = inputEl.value.trim();
  if (!text || streaming) return;

  streaming = true;
  sendBtn.disabled = true;
  inputEl.value = "";
  inputEl.style.height = "auto";

  addUserMessage(text);
  const bubble = createAiMessage();

  let aiContent = "";

  try {
    const resp = await fetch("/agent/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text }),
    });

    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = decoder.decode(value, { stream: true });
      aiContent += chunk;
      appendToBubble(bubble, chunk);
    }

    finalizeBubble(bubble);
  } catch (err) {
    if (aiContent) {
      finalizeBubble(bubble);
    } else {
      showError(bubble, err.message);
    }
  } finally {
    streaming = false;
    sendBtn.disabled = false;
    inputEl.focus();
  }
}

async function clearChat() {
  await fetch("/agent/clear", { method: "POST" });
  messagesEl.innerHTML = "";
  const w = document.createElement("div");
  w.className = "welcome";
  w.id = "welcome";
  w.innerHTML =
    '<div class="welcome-icon">&#9672;</div><h2>开始对话</h2><p>在下方输入框中发送消息，验证 Agent 的流式对话能力</p>';
  messagesEl.appendChild(w);
}

sendBtn.addEventListener("click", sendMessage);
clearBtn.addEventListener("click", clearChat);

inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

inputEl.addEventListener("input", () => {
  inputEl.style.height = "auto";
  inputEl.style.height = Math.min(inputEl.scrollHeight, 120) + "px";
});
