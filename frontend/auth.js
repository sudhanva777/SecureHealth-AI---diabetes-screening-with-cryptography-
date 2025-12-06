const API_BASE = "/api";
const TOKEN_KEY = "token";
const USER_KEY = "securehealth_user";
const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const passwordPattern = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$/;

const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const socialButtons = document.querySelectorAll(".social-btn");

function setLoading(button, isLoading) {
  if (!button) return;
  if (isLoading) {
    button.dataset.originalText = button.textContent.trim();
    button.textContent = button.dataset.loading || "Please wait...";
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
  }
}

function setMessage(element, text, isSuccess = false) {
  if (!element) return;
  element.textContent = text || "";
  element.classList.remove("success", "shake", "show");
  if (!text) return;
  element.classList.add("show");
  if (isSuccess) {
    element.classList.add("success");
  } else {
    element.classList.remove("success");
    element.classList.add("shake");
  }
}

function validateLoginPayload(email, password) {
  if (!emailPattern.test(email)) {
    return "Please enter a valid email.";
  }
  if (!password) {
    return "Password is required.";
  }
  return null;
}

function validateRegisterPayload(payload) {
  if (!emailPattern.test(payload.email)) {
    return "Please provide a valid email address.";
  }
  if (!passwordPattern.test(payload.password)) {
    return "Password must be 8+ chars with uppercase, lowercase, and a number.";
  }
  if (payload.password !== payload.confirm_password) {
    return "Passwords do not match.";
  }
  if (!/^\d+$/.test(payload.phone)) {
    return "Phone number must contain only digits.";
  }
  const ageValue = Number(payload.age);
  if (Number.isNaN(ageValue) || ageValue < 1 || ageValue > 120) {
    return "Age must be between 1 and 120.";
  }
  if (!payload.nationality.trim()) {
    return "Nationality cannot be empty.";
  }
  if (payload.address.trim().length < 5) {
    return "Address must be at least 5 characters.";
  }
  if (!ALLOWED_ROLES.includes(payload.role)) {
    return "Please select a valid role.";
  }
  return null;
}

const ALLOWED_ROLES = ["patient", "doctor", "admin"];

async function handleLoginSubmit(event) {
  event.preventDefault();
  const email = loginForm.email.value.trim().toLowerCase();
  const password = loginForm.password.value;
  const messageEl = document.getElementById("login-message");
  const validationError = validateLoginPayload(email, password);
  if (validationError) {
    setMessage(messageEl, validationError);
    return;
  }
  const button = loginForm.querySelector("button[type='submit']");
  try {
    setLoading(button, true);
    setMessage(messageEl, "");
    const response = await fetch(`${API_BASE}/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || "Unable to login." );
    }
    localStorage.setItem(TOKEN_KEY, data.access_token);
    localStorage.setItem(USER_KEY, JSON.stringify(data.user));
    setMessage(messageEl, "Login successful. Redirecting...", true);
    setTimeout(() => {
      window.location.href = "/frontend/dashboard.html";
    }, 600);
  } catch (error) {
    setMessage(messageEl, error.message || "Something went wrong.");
  } finally {
    setLoading(button, false);
  }
}

async function handleRegisterSubmit(event) {
  event.preventDefault();
  const formData = new FormData(registerForm);
  const payload = Object.fromEntries(formData.entries());
  payload.email = payload.email.trim().toLowerCase();
  payload.phone = payload.phone.trim();
  payload.address = payload.address.trim();
  payload.nationality = payload.nationality.trim();
  payload.role = (payload.role || "patient").toLowerCase();
  const messageEl = document.getElementById("register-message");
  const validationError = validateRegisterPayload(payload);
  if (validationError) {
    setMessage(messageEl, validationError);
    return;
  }
  const button = registerForm.querySelector("button[type='submit']");
  try {
    setLoading(button, true);
    setMessage(messageEl, "");
    const response = await fetch(`${API_BASE}/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: payload.name.trim(),
        phone: payload.phone,
        age: Number(payload.age),
        nationality: payload.nationality,
        address: payload.address,
        email: payload.email,
        password: payload.password,
        role: payload.role,
      }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || "Unable to register.");
    }
    setMessage(messageEl, data.message || "Registration successful.", true);
    setTimeout(() => {
      window.location.href = "/frontend/login.html";
    }, 900);
  } catch (error) {
    setMessage(messageEl, error.message || "Something went wrong.");
  } finally {
    setLoading(button, false);
  }
}

function attachSocialHandlers() {
  socialButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const provider = button.dataset.provider || "social";
      setMessage(
        document.getElementById("login-message") || document.getElementById("register-message"),
        `${provider.toUpperCase()} login will be available soon.`
      );
    });
  });
}

function redirectIfAuthenticated() {
  if (localStorage.getItem(TOKEN_KEY)) {
    window.location.href = "/frontend/dashboard.html";
  }
}

function logout() {
  localStorage.removeItem("token");
  window.location.href = "/frontend/login.html";
}

if (loginForm) {
  redirectIfAuthenticated();
  loginForm.addEventListener("submit", handleLoginSubmit);
}
if (registerForm) {
  redirectIfAuthenticated();
  registerForm.addEventListener("submit", handleRegisterSubmit);
}
attachSocialHandlers();
window.logout = logout;
