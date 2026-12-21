/* =====================================================================
   GreenLeaf Grocers — Shared UI Interactions & Category Image Mapper
   ===================================================================== */

(function () {
  "use strict";

  // Maps all 8 database categories to bespoke studio photography in static/images/
  const CATEGORY_IMAGES = {
    Fruits: "/static/images/cat_fruits.jpg",
    Vegetables: "/static/images/cat_vegetables.jpg",
    Dairy: "/static/images/cat_dairy.jpg",
    Beverages: "/static/images/cat_beverages.jpg",
    Snacks: "/static/images/cat_snacks.jpg",
    Bakery: "/static/images/cat_bakery.jpg",
    Grains: "/static/images/cat_grains.jpg",
    Household: "/static/images/cat_household.jpg",
  };

  window.getCategoryImage = function (category) {
    return CATEGORY_IMAGES[category] || "/static/images/cat_vegetables.jpg";
  };

  window.getCSRFToken = function () {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  };

  window.formatCurrency = function (value) {
    const num = Number(value || 0);
    return "₹" + num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };

  window.escapeHtml = function (str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  };

  window.showToast = function (message, type = "success", duration = 4500) {
    let container = document.getElementById("glToastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "glToastContainer";
      container.className = "gl-toast-container";
      document.body.appendChild(container);
    }

    const iconMap = {
      success: "bi-check-circle-fill text-success",
      danger: "bi-exclamation-circle-fill text-danger",
      warning: "bi-exclamation-triangle-fill text-warning",
      info: "bi-info-circle-fill text-primary",
    };

    const toast = document.createElement("div");
    toast.className = `gl-toast toast-${type}`;
    toast.setAttribute("role", "alert");
    toast.innerHTML = `
      <i class="bi ${iconMap[type] || iconMap.info} fs-5 lh-1"></i>
      <div class="flex-grow-1 lh-sm">${escapeHtml(message)}</div>
      <button type="button" class="btn-close btn-sm ms-1" aria-label="Close" style="font-size: 0.65rem;"></button>
    `;
    toast.querySelector(".btn-close").addEventListener("click", () => toast.remove());
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.transition = "opacity 0.24s ease, transform 0.24s ease";
      toast.style.opacity = "0";
      toast.style.transform = "translateX(14px)";
      setTimeout(() => toast.remove(), 250);
    }, duration);
  };

  function initTopbarScroll() {
    const topbar = document.querySelector(".gl-topbar");
    if (!topbar) return;
    const onScroll = () => topbar.classList.toggle("scrolled", window.scrollY > 8);
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  function initSidebar() {
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("glSidebar");
    const backdrop = document.getElementById("glSidebarBackdrop");
    if (!toggleBtn || !sidebar) return;

    if (window.innerWidth >= 992 && localStorage.getItem("gl_sidebar_collapsed") === "true") {
      document.body.classList.add("sidebar-collapsed");
    }

    toggleBtn.addEventListener("click", function () {
      if (window.innerWidth < 992) {
        sidebar.classList.toggle("mobile-open");
        backdrop && backdrop.classList.toggle("show");
      } else {
        document.body.classList.toggle("sidebar-collapsed");
        localStorage.setItem("gl_sidebar_collapsed", document.body.classList.contains("sidebar-collapsed"));
        setTimeout(() => {
          document.querySelectorAll(".js-plotly-plot").forEach((el) => {
            if (window.Plotly) window.Plotly.Plots.resize(el);
          });
        }, 260);
      }
    });

    if (backdrop) {
      backdrop.addEventListener("click", function () {
        sidebar.classList.remove("mobile-open");
        backdrop.classList.remove("show");
      });
    }

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && sidebar.classList.contains("mobile-open")) {
        sidebar.classList.remove("mobile-open");
        backdrop && backdrop.classList.remove("show");
      }
    });
  }

  function initDeleteModal() {
    const modalEl = document.getElementById("confirmDeleteModal");
    if (!modalEl) return;
    const modal = new bootstrap.Modal(modalEl);
    const form = document.getElementById("confirmDeleteForm");
    const msgEl = document.getElementById("confirmDeleteMessage");
    const titleEl = document.getElementById("confirmDeleteTitle");

    document.addEventListener("click", function (event) {
      const trigger = event.target.closest("[data-delete-url]");
      if (!trigger) return;
      event.preventDefault();
      form.setAttribute("action", trigger.getAttribute("data-delete-url"));
      titleEl.textContent = trigger.getAttribute("data-delete-title") || "Confirm Delete";
      msgEl.textContent =
        trigger.getAttribute("data-delete-message") ||
        `Are you sure you want to permanently delete "${trigger.getAttribute("data-delete-name") || "this record"}"? This action cannot be undone.`;
      modal.show();
    });
  }

  function initTopbarDate() {
    const el = document.getElementById("topbarDateChip");
    if (!el) return;
    el.textContent = new Date().toLocaleDateString("en-IN", {
      weekday: "short",
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  }

  window.renderPlotlyChart = function (containerId, figureData) {
    const el = document.getElementById(containerId);
    if (!el || !window.Plotly || !figureData) return;
    const layout = Object.assign({}, figureData.layout || {});
    layout.font = Object.assign({ family: "Inter, system-ui, sans-serif", size: 12, color: "#374a3c" }, layout.font || {});
    window.Plotly.react(el, figureData.data || [], layout, { responsive: true, displayModeBar: false });
  };

  let resizeTimer = null;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      document.querySelectorAll(".js-plotly-plot").forEach((el) => {
        if (window.Plotly) window.Plotly.Plots.resize(el);
      });
    }, 120);
  });

  document.addEventListener("DOMContentLoaded", function () {
    initTopbarScroll();
    initTopbarDate();
    initSidebar();
    initDeleteModal();

    document.querySelectorAll("form.needs-validation").forEach((form) => {
      form.addEventListener("submit", function (event) {
        if (!form.checkValidity()) {
          event.preventDefault();
          event.stopPropagation();
        }
        form.classList.add("was-validated");
      });
    });

    const flashHolder = document.getElementById("serverFlashMessages");
    if (flashHolder) {
      try {
        const items = JSON.parse(flashHolder.dataset.messages || "[]");
        items.forEach(([category, message]) => {
          const map = { error: "danger", message: "info" };
          showToast(message, map[category] || category, 5200);
        });
      } catch (_err) {
        // ignore
      }
    }
  });
})();
