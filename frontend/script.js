const API_BASE = "/api";
const TOKEN_KEY = "token";
const USER_KEY = "securehealth_user";
const intFields = [
  "Pregnancies",
  "Glucose",
  "BloodPressure",
  "SkinThickness",
  "Insulin",
  "Age",
];
const floatFields = ["BMI", "DiabetesPedigreeFunction"];

const initialToken = localStorage.getItem(TOKEN_KEY);
if (!initialToken) {
  window.location.href = "/frontend/login.html";
}

const encryptForm = document.getElementById("encrypt-form");
const decryptForm = document.getElementById("decrypt-form");
const encryptResult = document.getElementById("encrypt-result");
const decryptResult = document.getElementById("decrypt-result");
const encryptPlaceholder = document.getElementById("encrypt-placeholder");
const resultPlaceholder = document.getElementById("result-placeholder");

const resultFileId = document.getElementById("result-file-id");
const resultKey = document.getElementById("result-key");
const resultQr = document.getElementById("result-qr");
const resultQrUrl = document.getElementById("result-qr-url");
const riskValue = document.getElementById("risk-value");
const riskPill = document.getElementById("risk-pill");
const reportLink = document.getElementById("report-link");
const copyKeyBtn = document.getElementById("copy-key");
const decryptFileIdInput = document.getElementById("decrypt-file-id");
const decryptKeyInput = document.getElementById("decrypt-key");
const patientNameInput = document.querySelector("input[name='patient_name']");
const startScreeningBtn = document.getElementById("start-screening");
const heightInput = document.getElementById("height_cm");
const weightInput = document.getElementById("weight_kg");
const bmiInput = document.getElementById("bmi");
let latestReportPath = null;
let cachedUser = null;

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function ensureAuthenticated() {
  if (!getToken()) {
    window.location.href = "/frontend/login.html";
  }
}

function authHeaders(extra = {}) {
  const token = getToken();
  return token
    ? {
        ...extra,
        Authorization: `Bearer ${token}`,
      }
    : extra;
}

function handleUnauthorized(response) {
  if (response.status === 401) {
    localStorage.removeItem("token");
    localStorage.removeItem(USER_KEY);
    window.location.href = "/frontend/login.html";
    return true;
  }
  return false;
}

async function hydrateUserProfile() {
  const stored = localStorage.getItem(USER_KEY);
  if (stored) {
    try {
      cachedUser = JSON.parse(stored);
    } catch {
      cachedUser = null;
    }
  }
  applyPatientPrefill();

  const token = getToken();
  if (!token) return;
  try {
    const response = await fetch(`${API_BASE}/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (response.status === 401) {
      handleUnauthorized(response);
      return;
    }
    const data = await response.json();
    cachedUser = data;
    localStorage.setItem(USER_KEY, JSON.stringify(data));
    applyPatientPrefill();
  } catch {
    // ignore but keep stored profile if any
  }
}

function applyPatientPrefill() {
  if (patientNameInput && cachedUser?.name && !patientNameInput.value) {
    patientNameInput.value = cachedUser.name;
  }
}

function formToPayload(form) {
  const formData = new FormData(form);
  const payload = {};
  formData.forEach((value, key) => {
    payload[key] = value.trim();
  });

  intFields.forEach((key) => {
    if (payload[key] !== undefined && payload[key] !== "") {
      payload[key] = Number(payload[key]);
    }
  });
  floatFields.forEach((key) => {
    if (payload[key] !== undefined && payload[key] !== "") {
      payload[key] = parseFloat(payload[key]);
    }
  });
  return payload;
}

function validatePayload(payload) {
  const numericKeys = [...intFields, ...floatFields];
  for (const key of numericKeys) {
    const value = payload[key];
    if (value === undefined || Number.isNaN(value) || value < 0) {
      return false;
    }
  }
  return true;
}

function togglePanel(panel, placeholder, show) {
  if (!panel || !placeholder) return;
  if (show) {
    panel.classList.remove("hidden");
    placeholder.classList.add("hidden");
  } else {
    panel.classList.add("hidden");
    placeholder.classList.remove("hidden");
  }
}

function setLoading(button, isLoading) {
  if (!button) return;
  if (isLoading) {
    button.dataset.originalText = button.textContent.trim();
    button.textContent = button.dataset.loading || "Processing...";
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
  }
}

function assignRiskColor(riskPercent) {
  const normalized = riskPercent > 1 ? riskPercent / 100 : riskPercent;
  riskPill.classList.remove("green", "yellow", "red");
  if (normalized < 0.3) {
    riskPill.classList.add("green");
  } else if (normalized < 0.6) {
    riskPill.classList.add("yellow");
  } else {
    riskPill.classList.add("red");
  }
}

function smoothScrollTo(element) {
  if (!element) return;
  element.scrollIntoView({ behavior: "smooth", block: "center" });
}

function updateBMI() {
  const h = parseFloat(document.getElementById("height_cm").value);
  const w = parseFloat(document.getElementById("weight_kg").value);

  if (!isNaN(h) && !isNaN(w) && h > 0) {
    const bmi = w / Math.pow(h / 100, 2);
    document.getElementById("bmi").value = bmi.toFixed(1);
  } else {
    document.getElementById("bmi").value = "";
  }
}

function getOrDefault(id, fallback) {
  const val = parseFloat(document.getElementById(id).value);
  return isNaN(val) ? fallback : val;
}

function collectIntakePayload() {
  const patientName = document.getElementById("patient_name").value.trim();
  const heightValue = getOrDefault("height_cm", null);
  const weightValue = getOrDefault("weight_kg", null);
  const bmiValue = parseFloat(document.getElementById("bmi").value);
  const hasAnthro = typeof heightValue === "number" && typeof weightValue === "number";
  const resolvedBMI = !Number.isNaN(bmiValue) && hasAnthro ? bmiValue : 25;

  // Symptoms object is already defined globally and updated by toggle clicks

  return {
    patient_name: patientName,
    height_cm: heightValue,
    weight_kg: weightValue,
    Pregnancies: getOrDefault("pregnancies", 0),
    Glucose: getOrDefault("glucose", 120),
    BloodPressure: getOrDefault("blood_pressure", 70),
    SkinThickness: getOrDefault("skin_thickness", 20),
    Insulin: getOrDefault("insulin", 80),
    BMI: resolvedBMI,
    DiabetesPedigreeFunction: getOrDefault("dpf", 0.5),
    Age: getOrDefault("age", 40),
    symptoms: { ...symptoms },
  };
}

async function handleEncryptSubmit(event) {
  event.preventDefault();
  const payload = collectIntakePayload();
  if (!payload.patient_name) {
    alert("Please provide the patient name.");
    return;
  }

  const button = encryptForm.querySelector("button[type='submit']");
  try {
    setLoading(button, true);
    const response = await fetch(`${API_BASE}/submit`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    });

    if (handleUnauthorized(response)) return;
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || "Unable to encrypt data.");
    }

    const data = await response.json();
    resultFileId.textContent = data.file_id;
    resultKey.textContent = data.encryption_key;
    resultQr.src = `data:image/png;base64,${data.qr_base64}`;
    resultQr.alt = "Encrypted access QR";
    resultQrUrl.textContent = data.qr_url;

    decryptFileIdInput.value = data.file_id;
    decryptKeyInput.value = data.encryption_key;

    togglePanel(encryptResult, encryptPlaceholder, true);
    smoothScrollTo(document.getElementById("section-encrypted"));
  } catch (error) {
    alert(error.message);
    togglePanel(encryptResult, encryptPlaceholder, false);
  } finally {
    setLoading(button, false);
  }
}

async function handleDecryptSubmit(event) {
  event.preventDefault();
  const payload = formToPayload(decryptForm);
  if (!payload.file_id || !payload.encryption_key) {
    alert("File ID and Encryption Key are required.");
    return;
  }

  const button = decryptForm.querySelector("button[type='submit']");
  try {
    setLoading(button, true);
    const response = await fetch(`${API_BASE}/decrypt`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    });

    if (handleUnauthorized(response)) return;
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || "Unable to decrypt data.");
    }

    const data = await response.json();
    const numericRisk = Number(data.risk);
    const displayValue = Number.isFinite(numericRisk)
      ? `${numericRisk.toFixed(2)}%`
      : `${data.risk}`;

    riskValue.textContent = displayValue;
    assignRiskColor(Number(data.risk));
    latestReportPath = data.report_url;
    reportLink.classList.remove("disabled");

    togglePanel(decryptResult, resultPlaceholder, true);
    smoothScrollTo(document.getElementById("section-result"));
  } catch (error) {
    alert(error.message);
    togglePanel(decryptResult, resultPlaceholder, false);
  } finally {
    setLoading(button, false);
  }
}

function populateDecryptFromQuery() {
  const params = new URLSearchParams(window.location.search);
  const fileId = params.get("file_id");
  const key = params.get("key");
  if (fileId) {
    decryptFileIdInput.value = fileId;
  }
  if (key) {
    decryptKeyInput.value = key;
  }
}

async function copyKeyToClipboard() {
  const key = resultKey.textContent.trim();
  if (!key) return;
  try {
    await navigator.clipboard.writeText(key);
    copyKeyBtn.classList.add("copied");
    setTimeout(() => copyKeyBtn.classList.remove("copied"), 1200);
  } catch (error) {
    alert("Unable to copy key to clipboard.");
  }
}

async function handleReportDownload(event) {
  event.preventDefault();
  if (!latestReportPath) return;
  try {
    const response = await fetch(latestReportPath, {
      headers: authHeaders(),
    });
    if (handleUnauthorized(response)) return;
    if (!response.ok) {
      throw new Error("Unable to download report.");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `diabetes_report_${Date.now()}.pdf`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  } catch (error) {
    alert(error.message);
  }
}

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem(USER_KEY);
  window.location.href = "/frontend/login.html";
}

ensureAuthenticated();
hydrateUserProfile();

if (encryptForm) {
  encryptForm.addEventListener("submit", handleEncryptSubmit);
}
if (decryptForm) {
  decryptForm.addEventListener("submit", handleDecryptSubmit);
}
if (copyKeyBtn) {
  copyKeyBtn.addEventListener("click", copyKeyToClipboard);
}
if (reportLink) {
  reportLink.addEventListener("click", handleReportDownload);
}

populateDecryptFromQuery();

startScreeningBtn?.addEventListener("click", () => {
  document.getElementById("section-entry")?.scrollIntoView({ behavior: "smooth" });
});

if (heightInput && weightInput) {
  heightInput.addEventListener("input", updateBMI);
  weightInput.addEventListener("input", updateBMI);
}

if (bmiInput) {
  bmiInput.readOnly = true;
}

// Symptom-Based Auto-Estimation System
const autoEstimateBtn = document.getElementById("auto-estimate-btn");

// Symptoms object storing 0 (NO) or 1 (YES)
let symptoms = {
  frequent_urination: 0,
  excessive_thirst: 0,
  excessive_hunger: 0,
  fatigue: 0,
  blurred_vision: 0,
  overweight: 0,
  family_history: 0,
  high_blood_pressure: 0,
  past_high_sugar_test: 0,
};

// Initialize symptom card toggles
document.querySelectorAll(".symptom-card").forEach((card) => {
  const toggleBtn = card.querySelector(".symptom-state-toggle");
  
  // Handle card click
  card.addEventListener("click", function (e) {
    // Don't trigger if clicking the toggle button itself
    if (e.target === toggleBtn || toggleBtn.contains(e.target)) {
      return;
    }
    
    toggleSymptom(card);
  });
  
  // Handle toggle button click
  if (toggleBtn) {
    toggleBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      toggleSymptom(card);
    });
  }
});

function toggleSymptom(card) {
  const key = card.dataset.key;
  if (!key) return;

  const isYes = symptoms[key] === 1;
  symptoms[key] = isYes ? 0 : 1;

  const stateLabel = card.querySelector(".state");
  if (stateLabel) {
    stateLabel.textContent = isYes ? "NO" : "YES";
  }

  const toggleBtn = card.querySelector(".symptom-state-toggle");
  if (toggleBtn) {
    toggleBtn.classList.toggle("yes", !isYes);
  }

  card.classList.toggle("active", !isYes);
}

// Auto-estimate function
function autoEstimateValues() {
  // Count total symptoms (excluding family_history for glucose calculation)
  const symptomsForGlucose = [
    "frequent_urination",
    "excessive_thirst",
    "excessive_hunger",
    "fatigue",
    "blurred_vision",
    "overweight",
    "high_blood_pressure",
    "past_high_sugar_test"
  ];
  
  const symptomCount = symptomsForGlucose.filter(s => symptoms[s] === 1).length;
  
  // Calculate Glucose
  let glucose = 90;
  if (symptomCount >= 4) {
    glucose = 155;
  } else if (symptomCount >= 2) {
    glucose = 125;
  } else if (symptomCount === 1) {
    glucose = 102;
  }
  
  // Calculate Insulin
  let insulin = 8;
  const isOverweight = symptoms["overweight"] === 1;
  const hasFamilyHistory = symptoms["family_history"] === 1;
  const hasMetabolicSymptoms = symptoms["fatigue"] === 1 || 
                                symptoms["excessive_hunger"] === 1 || 
                                symptoms["excessive_thirst"] === 1;
  
  if (isOverweight && hasFamilyHistory) {
    insulin = 25;
  } else if (isOverweight) {
    insulin = 18;
  } else if (hasMetabolicSymptoms) {
    insulin = 14;
  }
  
  // Calculate DPF (Diabetes Pedigree Function)
  const dpf = hasFamilyHistory ? 1.2 : 0.47;
  
  // Auto-fill form fields
  const glucoseInput = document.getElementById("glucose");
  const insulinInput = document.getElementById("insulin");
  const dpfInput = document.getElementById("dpf");
  
  if (glucoseInput) {
    glucoseInput.value = glucose;
    // Trigger input event to ensure form validation
    glucoseInput.dispatchEvent(new Event("input", { bubbles: true }));
  }
  
  if (insulinInput) {
    insulinInput.value = insulin;
    insulinInput.dispatchEvent(new Event("input", { bubbles: true }));
  }
  
  if (dpfInput) {
    dpfInput.value = dpf.toFixed(2);
    dpfInput.dispatchEvent(new Event("input", { bubbles: true }));
  }
  
  // Show feedback
  const btn = autoEstimateBtn;
  const originalText = btn.textContent;
  btn.textContent = "Values Estimated!";
  btn.style.background = "#18a558";
  
  setTimeout(() => {
    btn.textContent = originalText;
    btn.style.background = "";
  }, 2000);
  
  // Scroll to form
  document.getElementById("section-entry")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

if (autoEstimateBtn) {
  autoEstimateBtn.addEventListener("click", autoEstimateValues);
}

window.logout = logout;
