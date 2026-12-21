/**
 * Shared Chart.js initializers and live telemetry polling helpers for Smart AQI SaaS.
 */

window.SmartAQI = (function () {
  function getAqiColor(aqi) {
    if (aqi <= 50) return "#16a34a";
    if (aqi <= 100) return "#0ea5e9";
    if (aqi <= 200) return "#eab308";
    if (aqi <= 300) return "#f97316";
    if (aqi <= 400) return "#ef4444";
    return "#991b1b";
  }

  function renderAqiGauge(canvasId, aqiValue) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return null;

    const clamped = Math.max(0, Math.min(500, Number(aqiValue) || 0));
    const activeColor = getAqiColor(clamped);
    const remaining = 500 - clamped;

    return new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: ["Current AQI", "Headroom"],
        datasets: [
          {
            data: [clamped, remaining],
            backgroundColor: [activeColor, "#e2e8f0"],
            borderWidth: 0,
            borderRadius: [10, 0],
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        rotation: -90,
        circumference: 180,
        cutout: "78%",
        plugins: {
          legend: { display: false },
          tooltip: { enabled: false },
        },
        animation: { duration: 600 },
      },
    });
  }

  function updateAqiGauge(chartInstance, aqiValue) {
    if (!chartInstance) return;
    const clamped = Math.max(0, Math.min(500, Number(aqiValue) || 0));
    chartInstance.data.datasets[0].data = [clamped, 500 - clamped];
    chartInstance.data.datasets[0].backgroundColor = [getAqiColor(clamped), "#e2e8f0"];
    chartInstance.update();
  }

  function renderTrendChart(canvasId, payload) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined" || !payload) return null;

    const ctx = canvas.getContext("2d");
    const gradient = ctx.createLinearGradient(0, 0, 0, 260);
    gradient.addColorStop(0, "rgba(15, 118, 110, 0.22)");
    gradient.addColorStop(1, "rgba(15, 118, 110, 0.0)");

    return new Chart(canvas, {
      type: "line",
      data: {
        labels: payload.labels || [],
        datasets: [
          {
            label: "AQI (Indian NAQI)",
            data: payload.aqi || [],
            borderColor: "#0f766e",
            backgroundColor: gradient,
            borderWidth: 2.5,
            fill: true,
            tension: 0.35,
            pointRadius: 3,
            pointHoverRadius: 5,
          },
          {
            label: "PM2.5 (µg/m³)",
            data: payload.pm25 || [],
            borderColor: "#0284c7",
            borderWidth: 2,
            borderDash: [4, 4],
            fill: false,
            tension: 0.35,
            pointRadius: 2,
          },
          {
            label: "PM10 (µg/m³)",
            data: payload.pm10 || [],
            borderColor: "#f97316",
            borderWidth: 2,
            fill: false,
            tension: 0.35,
            pointRadius: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            position: "top",
            labels: { usePointStyle: true, boxWidth: 8, font: { size: 12 } },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: "#64748b", font: { size: 11 } },
          },
          y: {
            beginAtZero: true,
            grid: { color: "#f1f5f9" },
            ticks: { color: "#64748b", font: { size: 11 } },
          },
        },
      },
    });
  }

  function initSidebarToggle() {
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    if (!toggleBtn || !sidebar) return;

    function closeSidebar() {
      sidebar.classList.remove("show");
      if (backdrop) backdrop.classList.add("d-none");
    }

    toggleBtn.addEventListener("click", function () {
      const opening = !sidebar.classList.contains("show");
      sidebar.classList.toggle("show", opening);
      if (backdrop) backdrop.classList.toggle("d-none", !opening);
    });

    if (backdrop) {
      backdrop.addEventListener("click", closeSidebar);
    }
  }

  document.addEventListener("DOMContentLoaded", initSidebarToggle);

  return {
    getAqiColor: getAqiColor,
    renderAqiGauge: renderAqiGauge,
    updateAqiGauge: updateAqiGauge,
    renderTrendChart: renderTrendChart,
  };
})();
