(() => {
  const params = new URLSearchParams(window.location.search);
  const loanId = params.get("loan_id") || "LN-48213";
  const backendOrigin = (window.KIRAN_CONFIG && window.KIRAN_CONFIG.backendOrigin) || window.location.origin;

  const consoleTitle = document.getElementById("console-title");
  const statusPill = document.getElementById("status-pill");
  const transcriptEl = document.getElementById("transcript");
  const sentimentFill = document.getElementById("sentiment-fill");
  const sentimentLabel = document.getElementById("sentiment-label");
  const ledgerOutstanding = document.getElementById("ledger-outstanding");
  const ledgerOverdue = document.getElementById("ledger-overdue");
  const ledgerLastPaid = document.getElementById("ledger-last-paid");
  const ledgerDueDate = document.getElementById("ledger-due-date");
  const actionLog = document.getElementById("action-log");
  const takeOverBtn = document.getElementById("take-over-btn");
  const approveBtn = document.getElementById("approve-btn");

  const DISTRESS_WORDS = [
    "job", "naukri", "chali gayi", "nahi de sakta", "nahi de sakti", "problem",
    "mushkil", "bimari", "hospital", "paisa nahi", "pareshan",
  ];

  function renderLedger(loan) {
    if (!loan || loan.error) return;
    ledgerOutstanding.textContent = `₹${loan.outstanding}`;
    ledgerOverdue.textContent = loan.days_overdue;
    ledgerLastPaid.textContent = loan.last_paid;
    ledgerDueDate.textContent = loan.due_date;
    consoleTitle.textContent = `Live Call · Loan #${loan.loan_id} · ${loan.borrower_name}`;
  }

  async function loadLoan() {
    const res = await fetch(`${backendOrigin}/api/loans/${loanId}`);
    const loan = await res.json();
    renderLedger(loan);
  }

  let activeBubble = null;

  function appendBubble(speaker, text) {
    if (!activeBubble || activeBubble.speaker !== speaker) {
      const bubble = document.createElement("div");
      bubble.className = `bubble ${speaker === "kiran" ? "kiran" : "borrower"}`;
      const label = document.createElement("span");
      label.className = "speaker";
      label.textContent = speaker === "kiran" ? "Kiran" : "Borrower";
      bubble.appendChild(label);
      const textNode = document.createTextNode("");
      bubble.appendChild(textNode);
      transcriptEl.appendChild(bubble);
      activeBubble = { speaker, textNode, fullText: "" };
    }
    // Gemini streams output_transcription as word-by-word deltas, so
    // consecutive deltas from the same speaker are merged into one bubble
    // instead of each becoming its own message.
    activeBubble.fullText += text;
    activeBubble.textNode.nodeValue = activeBubble.fullText;
    transcriptEl.scrollTop = transcriptEl.scrollHeight;

    if (speaker === "borrower") updateSentiment(activeBubble.fullText);
  }

  function updateSentiment(text) {
    const lower = text.toLowerCase();
    const hit = DISTRESS_WORDS.some((w) => lower.includes(w));
    const score = hit ? 0.85 : 0.2;
    sentimentFill.style.left = `${score * 100}%`;
    sentimentLabel.textContent = hit ? "High distress · possible hardship" : "Calm / neutral";
  }

  function appendAction(text) {
    const li = document.createElement("li");
    li.textContent = text;
    actionLog.appendChild(li);
  }

  function describeToolCall(name, args, result) {
    switch (name) {
      case "get_loan_status":
        return "Checked live ledger";
      case "propose_payment_plan":
        return `Checked policy for a ${args.requested_extension_days}-day extension`;
      case "update_ledger":
        return `Updated ledger · new due date ${result.new_due_date}`;
      case "generate_payment_link":
        return `Sent payment link for ₹${result.amount}`;
      case "create_ticket":
        return `Raised ticket (#${result.ticket_id}) · ${args.reason}`;
      case "escalate_to_human":
        return `Flagged for escalation · ${args.reason}`;
      case "search_policy":
        return `Looked up policy: "${args.query}"`;
      default:
        return name;
    }
  }

  function connect() {
    const wsOrigin = backendOrigin.replace(/^http/, "ws");
    const ws = new WebSocket(`${wsOrigin}/ws/officer/${loanId}`);

    ws.onmessage = (event) => {
      const payload = JSON.parse(event.data);
      switch (payload.type) {
        case "call_started":
          statusPill.textContent = "LIVE";
          statusPill.className = "pill";
          activeBubble = null;
          break;
        case "call_ended":
          statusPill.textContent = "ENDED";
          statusPill.className = "pill resolved";
          break;
        case "transcript":
          appendBubble(payload.speaker, payload.text);
          break;
        case "tool_call":
          appendAction(describeToolCall(payload.name, payload.args, payload.result));
          if (payload.name === "get_loan_status") renderLedger(payload.result);
          if (payload.name === "update_ledger") ledgerDueDate.textContent = payload.result.new_due_date;
          break;
        case "escalated":
          statusPill.textContent = "ESCALATED — NEEDS HUMAN";
          statusPill.className = "pill escalated";
          break;
        case "officer_took_over":
          statusPill.textContent = "WITH OFFICER";
          statusPill.className = "pill escalated";
          break;
        default:
          break;
      }
    };

    ws.onclose = () => setTimeout(connect, 1500);
  }

  takeOverBtn.addEventListener("click", async () => {
    await fetch(`${backendOrigin}/api/loans/${loanId}/take_over`, { method: "POST" });
  });

  approveBtn.addEventListener("click", async () => {
    const days = window.prompt("Approve extension of how many days?", "7");
    if (!days) return;
    await fetch(`${backendOrigin}/api/loans/${loanId}/approve_restructuring?requested_extension_days=${encodeURIComponent(days)}`, {
      method: "POST",
    });
  });

  loadLoan();
  connect();
})();
