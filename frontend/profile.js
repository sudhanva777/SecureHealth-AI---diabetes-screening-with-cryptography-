const API_BASE = "/api";
const TOKEN_KEY = "token";
const USER_KEY = "securehealth_user";

const baseToken = localStorage.getItem(TOKEN_KEY);
if (!baseToken) {
  window.location.href = "/frontend/login.html";
}

const form = document.getElementById("profile-form");
const messageEl = document.getElementById("profile-message");

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function handleUnauthorized() {
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
  window.location.href = "/frontend/login.html";
}

async function fetchProfile() {
  const token = getToken();
  if (!token) {
    handleUnauthorized();
    return;
  }
  try {
    const response = await fetch(`${API_BASE}/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (response.status === 401) {
      handleUnauthorized();
      return;
    }
    const data = await response.json();
    localStorage.setItem(USER_KEY, JSON.stringify(data));
    populateForm(data);
  } catch (error) {
    messageEl.textContent = "Unable to load profile.";
  }
}

function populateForm(data) {
  form.name.value = data.name || "";
  form.phone.value = data.phone || "";
  form.age.value = data.age ?? "";
  form.nationality.value = data.nationality || "";
  form.address.value = data.address || "";
  form.role.value = data.role || "";
}

form?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const token = getToken();
  if (!token) {
    handleUnauthorized();
    return;
  }
  const payload = {
    name: form.name.value,
    phone: form.phone.value,
    nationality: form.nationality.value,
    address: form.address.value,
    age: form.age.value ? Number(form.age.value) : null,
  };
  try {
    messageEl.textContent = "";
    const response = await fetch(`${API_BASE}/update_profile`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    if (response.status === 401) {
      handleUnauthorized();
      return;
    }
    if (!response.ok) {
      throw new Error(data.detail || "Unable to update profile.");
    }
    messageEl.textContent = data.message || "Profile updated.";
    fetchProfile();
  } catch (error) {
    messageEl.textContent = error.message;
  }
});

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
  window.location.href = "/frontend/login.html";
}

fetchProfile();
window.logout = logout;
