// Frontend logic for the Health Predictor app.

// keep all patients in memory so we can filter without a server hit
let patients = [];
let editingId = null;
let pendingDeleteId = null;
let searchText = "";

const tbody = document.getElementById("patientsBody");
const alertHost = document.getElementById("alertHost");
const searchInput = document.getElementById("searchInput");
const form = document.getElementById("patientForm");
const modalTitle = document.getElementById("patientModalLabel");
const submitBtn = document.getElementById("submitBtn");
const previewBtn = document.getElementById("previewBtn");
const previewBox = document.getElementById("previewBox");
const addBtn = document.getElementById("addPatientBtn");
const deleteName = document.getElementById("deleteName");
const confirmDeleteBtn = document.getElementById("confirmDeleteBtn");

const patientModal = new bootstrap.Modal(document.getElementById("patientModal"));
const deleteModal = new bootstrap.Modal(document.getElementById("deleteModal"));

const FIELDS = [
  "full_name",
  "date_of_birth",
  "email",
  "glucose",
  "haemoglobin",
  "cholesterol",
];


// --------------- API helpers ---------------

async function callApi(url, options = {}) {
  const res = await fetch(url, options);
  let body = {};
  try {
    body = await res.json();
  } catch (e) {
    body = {};
  }
  if (!res.ok) {
    const msg = (body.errors && body.errors.join(" ")) || body.error || "Request failed";
    const err = new Error(msg);
    err.payload = body;
    throw err;
  }
  return body;
}

function getPatients() {
  return callApi("/api/patients");
}

function createPatient(data) {
  return callApi("/api/patients", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

function updatePatient(id, data) {
  return callApi("/api/patients/" + id, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

function deletePatient(id) {
  return callApi("/api/patients/" + id, { method: "DELETE" });
}

function previewPrediction(data) {
  return callApi("/api/predict-preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}


// --------------- rendering ---------------

function escapeHtml(text) {
  if (text === null || text === undefined) return "";
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function conditionBadge(condition) {
  if (!condition) return '<span class="text-muted">—</span>';
  const first = condition.split(" ")[0];
  const known = ["Normal", "Anemia", "Diabetes", "Heart", "Multiple"];
  const cls = known.includes(first) ? "badge-" + first : "badge-Other";
  return '<span class="badge badge-condition ' + cls + '">' + escapeHtml(condition) + "</span>";
}

function renderTable() {
  const q = searchText.trim().toLowerCase();
  const rows = patients.filter(function (p) {
    if (!q) return true;
    return p.full_name.toLowerCase().includes(q) || p.email.toLowerCase().includes(q);
  });

  if (rows.length === 0) {
    const message = patients.length === 0
      ? "No patients yet — add your first record."
      : "No matches.";
    tbody.innerHTML =
      '<tr><td colspan="8" class="text-center text-muted py-5">' + message + "</td></tr>";
    return;
  }

  let html = "";
  for (const p of rows) {
    html += "<tr>";
    html += "<td>";
    html += '<div class="fw-semibold">' + escapeHtml(p.full_name) + "</div>";
    html += '<div class="text-muted small">' + conditionBadge(p.predicted_condition) + "</div>";
    html += "</td>";
    html += "<td>" + escapeHtml(p.date_of_birth) + "</td>";
    html += "<td>" + escapeHtml(p.email) + "</td>";
    html += '<td class="text-end">' + p.glucose + "</td>";
    html += '<td class="text-end">' + p.haemoglobin + "</td>";
    html += '<td class="text-end">' + p.cholesterol + "</td>";
    html += '<td class="remarks-cell">' + escapeHtml(p.remarks || "—") + "</td>";
    html += '<td class="text-end text-nowrap">';
    html += '<button class="btn btn-light btn-icon me-1" data-action="edit" data-id="' + p.id + '" title="Edit"><i class="bi bi-pencil-square"></i></button>';
    html += '<button class="btn btn-light btn-icon text-danger" data-action="delete" data-id="' + p.id + '" title="Delete"><i class="bi bi-trash3"></i></button>';
    html += "</td></tr>";
  }
  tbody.innerHTML = html;
}

function showAlert(message, kind) {
  kind = kind || "danger";
  const id = "a-" + Date.now();
  const html =
    '<div id="' + id + '" class="alert alert-' + kind + ' alert-dismissible fade show" role="alert">' +
    escapeHtml(message) +
    '<button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>' +
    "</div>";
  alertHost.insertAdjacentHTML("beforeend", html);
  setTimeout(function () {
    const el = document.getElementById(id);
    if (el) el.remove();
  }, 5000);
}


// --------------- form helpers ---------------

function getFormData() {
  const data = {};
  for (const name of FIELDS) {
    data[name] = document.getElementById(name).value;
  }
  return data;
}

function clearValidity() {
  for (const name of FIELDS) {
    const el = document.getElementById(name);
    el.classList.remove("is-invalid", "is-valid");
    const fb = el.parentElement.querySelector(".invalid-feedback");
    if (fb) fb.textContent = "";
  }
}

function setFieldError(name, msg) {
  const el = document.getElementById(name);
  if (!el) return;
  el.classList.add("is-invalid");
  const fb = el.parentElement.querySelector(".invalid-feedback");
  if (fb) fb.textContent = msg;
}

function validateClient(data) {
  // basic checks before sending to the server
  const errors = {};

  const namePattern = /^[A-Za-z][A-Za-z .'-]{1,119}$/;
  if (!data.full_name || !namePattern.test(data.full_name.trim())) {
    errors.full_name = "Enter a valid name (letters, spaces, 2-120 chars).";
  }

  if (!data.date_of_birth) {
    errors.date_of_birth = "Date of birth is required.";
  } else {
    const dob = new Date(data.date_of_birth);
    if (isNaN(dob.getTime())) {
      errors.date_of_birth = "Invalid date.";
    } else if (dob > new Date()) {
      errors.date_of_birth = "DOB cannot be in the future.";
    }
  }

  const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  if (!data.email || !emailPattern.test(data.email)) {
    errors.email = "Enter a valid email address.";
  }

  const ranges = {
    glucose: [20, 600],
    haemoglobin: [2, 25],
    cholesterol: [50, 600],
  };
  for (const name of Object.keys(ranges)) {
    const v = parseFloat(data[name]);
    const [lo, hi] = ranges[name];
    if (isNaN(v)) {
      errors[name] = name + " must be a number.";
    } else if (v < lo || v > hi) {
      errors[name] = name + " must be between " + lo + " and " + hi + ".";
    }
  }

  return errors;
}

function showServerErrors(serverErrors) {
  // try to map each error message back to its form field
  for (const msg of serverErrors) {
    const lower = msg.toLowerCase();
    let target = null;
    for (const f of FIELDS) {
      if (lower.includes(f) || lower.includes(f.replace("_", " "))) {
        target = f;
        break;
      }
    }
    if (target) setFieldError(target, msg);
  }
  showAlert(serverErrors.join(" "));
}


// --------------- modal handlers ---------------

function openCreateForm() {
  editingId = null;
  modalTitle.textContent = "Add patient";
  submitBtn.textContent = "Save";
  form.reset();
  document.getElementById("patientId").value = "";
  previewBox.classList.add("d-none");
  previewBox.textContent = "";
  clearValidity();
}

function openEditForm(patient) {
  editingId = patient.id;
  modalTitle.textContent = "Edit patient";
  submitBtn.textContent = "Update";
  document.getElementById("patientId").value = patient.id;
  document.getElementById("full_name").value = patient.full_name;
  document.getElementById("date_of_birth").value = patient.date_of_birth;
  document.getElementById("email").value = patient.email;
  document.getElementById("glucose").value = patient.glucose;
  document.getElementById("haemoglobin").value = patient.haemoglobin;
  document.getElementById("cholesterol").value = patient.cholesterol;
  previewBox.classList.remove("d-none");
  previewBox.textContent = patient.remarks || "";
  clearValidity();
  patientModal.show();
}


// --------------- event listeners ---------------

addBtn.addEventListener("click", openCreateForm);

searchInput.addEventListener("input", function (e) {
  searchText = e.target.value;
  renderTable();
});

tbody.addEventListener("click", function (e) {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const id = Number(btn.dataset.id);
  const patient = patients.find(function (p) { return p.id === id; });
  if (!patient) return;

  if (btn.dataset.action === "edit") {
    openEditForm(patient);
  } else if (btn.dataset.action === "delete") {
    pendingDeleteId = id;
    deleteName.textContent = patient.full_name;
    deleteModal.show();
  }
});

confirmDeleteBtn.addEventListener("click", async function () {
  if (pendingDeleteId === null) return;
  try {
    await deletePatient(pendingDeleteId);
    patients = patients.filter(function (p) { return p.id !== pendingDeleteId; });
    renderTable();
    showAlert("Patient deleted.", "success");
  } catch (err) {
    showAlert(err.message);
  } finally {
    pendingDeleteId = null;
    deleteModal.hide();
  }
});

previewBtn.addEventListener("click", async function () {
  clearValidity();
  const data = getFormData();
  const errors = validateClient(data);
  if (Object.keys(errors).length > 0) {
    for (const name of Object.keys(errors)) setFieldError(name, errors[name]);
    return;
  }

  previewBtn.disabled = true;
  previewBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Predicting...';
  try {
    const result = await previewPrediction(data);
    previewBox.textContent = result.remarks;
    previewBox.classList.remove("d-none");
  } catch (err) {
    if (err.payload && err.payload.errors) {
      showServerErrors(err.payload.errors);
    } else {
      showAlert(err.message);
    }
  } finally {
    previewBtn.disabled = false;
    previewBtn.innerHTML = '<i class="bi bi-magic me-1"></i> Preview AI prediction';
  }
});

form.addEventListener("submit", async function (e) {
  e.preventDefault();
  clearValidity();
  const data = getFormData();
  const errors = validateClient(data);
  if (Object.keys(errors).length > 0) {
    for (const name of Object.keys(errors)) setFieldError(name, errors[name]);
    return;
  }

  submitBtn.disabled = true;
  const original = submitBtn.textContent;
  submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Saving...';
  try {
    let saved;
    if (editingId) {
      saved = await updatePatient(editingId, data);
      patients = patients.map(function (p) { return p.id === saved.id ? saved : p; });
      showAlert("Patient updated.", "success");
    } else {
      saved = await createPatient(data);
      patients.unshift(saved);
      showAlert("Patient added with AI prediction.", "success");
    }
    renderTable();
    patientModal.hide();
  } catch (err) {
    if (err.payload && err.payload.errors) {
      showServerErrors(err.payload.errors);
    } else {
      showAlert(err.message);
    }
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = original;
  }
});


// --------------- initial load ---------------

getPatients()
  .then(function (data) {
    patients = data;
    renderTable();
  })
  .catch(function (err) {
    tbody.innerHTML =
      '<tr><td colspan="8" class="text-center text-danger py-5">Failed to load patients.</td></tr>';
    showAlert(err.message);
  });
