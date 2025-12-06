const API_BASE = "/api";
const TOKEN_KEY = "token";
const USER_KEY = "securehealth_user";

const bootToken = localStorage.getItem(TOKEN_KEY);
if (!bootToken) {
  window.location.href = "/frontend/login.html";
}

const userNameEl = document.getElementById("user-name");
const userRoleEl = document.getElementById("user-role");
const profileEmailEl = document.getElementById("profile-email");
const profilePhoneEl = document.getElementById("profile-phone");
const profileNationalityEl = document.getElementById("profile-nationality");
const screeningBtn = document.querySelector("[data-action='screening']");
const reportsBtn = document.querySelector("[data-action='reports']");
const profileBtn = document.querySelector("[data-action='profile']");

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function handleUnauthorized() {
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
  window.location.href = "/frontend/login.html";
}

async function fetchCurrentUser() {
  const token = getToken();
  if (!token) {
    handleUnauthorized();
    return;
  }
  const response = await fetch(`${API_BASE}/me`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (response.status === 401) {
    handleUnauthorized();
    return;
  }
  if (!response.ok) {
    console.error("Unable to fetch profile info");
    return;
  }
  const data = await response.json();
  localStorage.setItem(USER_KEY, JSON.stringify(data));
  hydrateDashboard(data);
}

function hydrateDashboard(user) {
  if (userNameEl) userNameEl.textContent = user.name || "Clinician";
  if (userRoleEl) userRoleEl.textContent = (user.role || "patient").toUpperCase();
  if (profileEmailEl) profileEmailEl.textContent = user.email || "—";
  if (profilePhoneEl) profilePhoneEl.textContent = user.phone || "—";
  if (profileNationalityEl) profileNationalityEl.textContent = user.nationality || "—";
}

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
  window.location.href = "/frontend/login.html";
}

function initActions() {
  if (screeningBtn) {
    screeningBtn.addEventListener("click", () => {
      window.location.href = "/frontend/index.html";
    });
  }
  if (reportsBtn) {
    reportsBtn.addEventListener("click", () => {
      window.location.href = "/frontend/reports.html";
    });
  }
  if (profileBtn) {
    profileBtn.addEventListener("click", () => {
      window.location.href = "/frontend/profile.html";
    });
  }
}

function ensureAuthenticatedView() {
  if (!getToken()) {
    handleUnauthorized();
  }
}

ensureAuthenticatedView();
initActions();
fetchCurrentUser();
window.logout = logout;
