const API_BASE = "/api";
const TOKEN_KEY = "token";
const USER_KEY = "securehealth_user";

const tableBody = document.getElementById("reports-table");
const tableElement = tableBody?.parentElement;
const emptyState = document.getElementById("empty-state");
const reportBadge = document.getElementById("report-count");
const initialToken = localStorage.getItem(TOKEN_KEY);
if (!initialToken) {
  window.location.href = "/frontend/login.html";
}

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function handleUnauthorized() {
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
  window.location.href = "/frontend/login.html";
}

async function loadReports() {
  const token = getToken();
  if (!token) {
    handleUnauthorized();
    return;
  }
  try {
    const response = await fetch(`${API_BASE}/my_reports`, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    });
    if (response.status === 401) {
      handleUnauthorized();
      return;
    }
    const data = await response.json();
    populateTable(data.reports || []);
  } catch (error) {
    populateTable([]);
  }
}

function populateTable(reports) {
  tableBody.innerHTML = "";
  if (reportBadge) {
    reportBadge.textContent = `${reports.length} Report${reports.length === 1 ? "" : "s"}`;
  }
  const hasReports = reports.length > 0;
  emptyState?.classList.toggle("hidden", hasReports);
  if (tableElement) {
    tableElement.style.display = hasReports ? "" : "none";
  }
  if (!hasReports) {
    return;
  }
  reports.forEach((record) => {
    const reportId = record.file_id || record.id;
    const timestamp = record.timestamp || record.created_at;
    const formattedTime = timestamp ? new Date(timestamp).toLocaleString() : "—";
    const riskScore =
      typeof record.risk === "number"
        ? record.risk
        : typeof record.risk_score === "number"
        ? record.risk_score
        : null;
    const riskDisplay = riskScore != null ? Number(riskScore).toFixed(2) : "—";
    const row = document.createElement("tr");
    row.innerHTML = `
      <td data-label="Report ID">${reportId}</td>
      <td data-label="Date">${formattedTime}</td>
      <td data-label="Risk %">${riskDisplay}</td>
      <td data-label="Actions">
        <button class="download-btn" onclick="downloadReport('${reportId}')">Download PDF</button>
        <button class="delete-btn" onclick="deleteReport('${reportId}')">Delete</button>
      </td>
    `;
    tableBody.appendChild(row);
  });
}

function downloadReport(id) {
  const token = getToken();
  if (!token) {
    handleUnauthorized();
    return;
  }
  window.location.href = `/api/download_pdf/${id}?token=${encodeURIComponent(token)}`;
}

async function deleteReport(id) {
  if (!confirm("Are you sure you want to delete this report?")) return;
  const token = getToken();
  if (!token) {
    handleUnauthorized();
    return;
  }
  try {
    const response = await fetch(`${API_BASE}/delete_report/${id}`, {
      method: "DELETE",
      headers: {
        Authorization: `Bearer ${token}`,
      },
    });
    if (response.status === 401) {
      handleUnauthorized();
      return;
    }
    if (!response.ok) {
      throw new Error("Failed to delete report.");
    }
    alert("Report deleted successfully.");
    loadReports();
  } catch (error) {
    alert(error.message);
  }
}

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
  window.location.href = "/frontend/login.html";
}

window.downloadReport = downloadReport;
window.deleteReport = deleteReport;
window.logout = logout;

loadReports();

