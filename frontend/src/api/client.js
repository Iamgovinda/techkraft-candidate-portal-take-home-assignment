const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

function getToken() {
  return localStorage.getItem("tk_token");
}

export function setToken(token) {
  if (token) localStorage.setItem("tk_token", token);
  else localStorage.removeItem("tk_token");
}

export function getStoredAuth() {
  const token = getToken();
  const role = localStorage.getItem("tk_role");
  const email = localStorage.getItem("tk_email");
  const userId = localStorage.getItem("tk_user_id");
  if (!token) return null;
  return { token, role, email, userId };
}

export function setStoredAuth({ access_token, role, email, user_id }) {
  setToken(access_token);
  localStorage.setItem("tk_role", role);
  localStorage.setItem("tk_email", email);
  localStorage.setItem("tk_user_id", user_id);
}

export function clearStoredAuth() {
  setToken(null);
  localStorage.removeItem("tk_role");
  localStorage.removeItem("tk_email");
  localStorage.removeItem("tk_user_id");
}

class ApiError extends Error {
  constructor(message, status, detail) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export async function apiRequest(path, { method = "GET", body, params } = {}) {
  let url = `${API_BASE_URL}${path}`;
  if (params) {
    const cleaned = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    );
    const qs = new URLSearchParams(cleaned).toString();
    if (qs) url += `?${qs}`;
  }

  const headers = { "Content-Type": "application/json" };
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(url, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (res.status === 204) return null;

  let data = null;
  try {
    data = await res.json();
  } catch {
    // no body
  }

  if (!res.ok) {
    const message = data?.detail || `Request failed with status ${res.status}`;
    throw new ApiError(message, res.status, data?.detail);
  }

  return data;
}

export function getApiBaseUrl() {
  return API_BASE_URL;
}
