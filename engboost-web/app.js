/* ==========================================================================
   EngBoost AI — Configuration & Interactive Logic
   Cập nhật link Zalo & Fanpage thật của bạn tại SITE_CONFIG bên dưới.
   ========================================================================== */

const SITE_CONFIG = {
  brandName: "EngBoost AI",
  // Thay số Zalo của bạn vào đây (VD: "https://zalo.me/0912345678")
  zaloUrl: "https://zalo.me/0000000000",
  zaloLabel: "Nhắn Zalo hỗ trợ (cập nhật link Zalo của bạn)",
  // Thay link Fanpage Facebook của bạn vào đây (VD: "https://m.me/engboostai")
  fanpageUrl: "https://www.facebook.com/",
  fanpageLabel: "Fanpage EngBoost AI (cập nhật link Fanpage của bạn)",
  // Tùy chọn: dán link Webhook Google Sheets / Formspree để tự lưu đơn hàng
  webhookUrl: ""
};

// 1. Bind contact links from SITE_CONFIG
function initContacts() {
  document.querySelectorAll('[data-contact="zalo"]').forEach((el) => {
    el.setAttribute("href", SITE_CONFIG.zaloUrl);
  });
  document.querySelectorAll('[data-contact="fanpage"]').forEach((el) => {
    el.setAttribute("href", SITE_CONFIG.fanpageUrl);
  });
  const zaloLabel = document.querySelector('[data-contact-label="zalo"]');
  if (zaloLabel) zaloLabel.textContent = SITE_CONFIG.zaloLabel;
  const fpLabel = document.querySelector('[data-contact-label="fanpage"]');
  if (fpLabel) fpLabel.textContent = SITE_CONFIG.fanpageLabel;
}

// 2. Interactive Hero Demo Tabs
function initDemoTabs() {
  const tabs = document.querySelectorAll("[data-demo-tab]");
  const panels = document.querySelectorAll("[data-demo-panel]");

  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.getAttribute("data-demo-tab");
      tabs.forEach((t) => {
        const active = t === tab;
        t.classList.toggle("is-active", active);
        t.setAttribute("aria-selected", String(active));
      });
      panels.forEach((p) => {
        p.classList.toggle("is-active", p.getAttribute("data-demo-panel") === target);
      });
    });
  });
}

// 3. Pricing Plan Buttons -> Scroll & Pre-select in Purchase Request Form
function initPlanSelectors() {
  const planSelect = document.getElementById("buyerPlan");
  const requestSection = document.getElementById("yeu-cau-mua");
  const form = document.getElementById("purchaseForm");
  const successBox = document.getElementById("requestSuccess");

  document.querySelectorAll("[data-select-plan]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const planValue = btn.getAttribute("data-select-plan");
      if (planSelect && planValue) {
        planSelect.value = planValue;
      }
      if (form && successBox) {
        form.hidden = false;
        successBox.hidden = true;
      }
      if (requestSection) {
        requestSection.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      const nameInput = document.getElementById("buyerName");
      if (nameInput) {
        setTimeout(() => nameInput.focus(), 450);
      }
    });
  });
}

// 4. Purchase Request Form Logic
function generateOrderCode() {
  const now = new Date();
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const dd = String(now.getDate()).padStart(2, "0");
  const rand = Math.floor(1000 + Math.random() * 9000);
  return `EB-${dd}${mm}-${rand}`;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  }
}

function initPurchaseForm() {
  const form = document.getElementById("purchaseForm");
  const errorBox = document.getElementById("formError");
  const successBox = document.getElementById("requestSuccess");
  const orderCodeEl = document.getElementById("orderCode");
  const orderSummaryEl = document.getElementById("orderSummary");
  const sendZaloBtn = document.getElementById("sendZaloBtn");
  const sendFanpageBtn = document.getElementById("sendFanpageBtn");
  const copySummaryBtn = document.getElementById("copySummaryBtn");
  const newRequestBtn = document.getElementById("newRequestBtn");
  const copyToast = document.getElementById("copyToast");

  if (!form) return;

  let currentSummary = "";

  const showToast = () => {
    if (!copyToast) return;
    copyToast.hidden = false;
    setTimeout(() => {
      copyToast.hidden = true;
    }, 3500);
  };

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.hidden = true;

    const name = document.getElementById("buyerName").value.trim();
    const contact = document.getElementById("buyerZalo").value.trim();
    const goal = document.getElementById("buyerGoal").value;
    const plan = document.getElementById("buyerPlan").value;
    const note = document.getElementById("buyerNote").value.trim();

    if (!name || !contact) {
      errorBox.textContent = "Vui lòng nhập Họ tên và Số Zalo / Facebook để nhận tài khoản.";
      errorBox.hidden = false;
      return;
    }

    const orderCode = generateOrderCode();
    const timestamp = new Date().toLocaleString("vi-VN");

    currentSummary = [
      `[YÊU CẦU MUA ${SITE_CONFIG.brandName}]`,
      `Mã đơn: ${orderCode}`,
      `Họ tên: ${name}`,
      `Liên hệ: ${contact}`,
      `Mục tiêu: ${goal}`,
      `Gói chọn: ${plan}`,
      note ? `Ghi chú: ${note}` : null,
      `Thời gian: ${timestamp}`
    ].filter(Boolean).join("\n");

    // Optional silent webhook submission (Google Sheets / Formspree)
    if (SITE_CONFIG.webhookUrl) {
      try {
        fetch(SITE_CONFIG.webhookUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ orderCode, name, contact, goal, plan, note, timestamp })
        });
      } catch {
        // Non-blocking fallback
      }
    }

    orderCodeEl.textContent = orderCode;
    orderSummaryEl.textContent = currentSummary;
    sendZaloBtn.setAttribute("href", SITE_CONFIG.zaloUrl);
    sendFanpageBtn.setAttribute("href", SITE_CONFIG.fanpageUrl);

    form.hidden = true;
    successBox.hidden = false;
    await copyText(currentSummary);
    showToast();
  });

  [sendZaloBtn, sendFanpageBtn, copySummaryBtn].forEach((btn) => {
    if (!btn) return;
    btn.addEventListener("click", async () => {
      if (currentSummary) {
        await copyText(currentSummary);
        showToast();
      }
    });
  });

  if (newRequestBtn) {
    newRequestBtn.addEventListener("click", () => {
      form.reset();
      successBox.hidden = true;
      form.hidden = false;
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initContacts();
  initDemoTabs();
  initPlanSelectors();
  initPurchaseForm();
});
