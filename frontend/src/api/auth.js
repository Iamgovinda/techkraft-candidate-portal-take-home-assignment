import { apiRequest } from "./client";

export function login(email, password) {
  return apiRequest("/auth/login", { method: "POST", body: { email, password } });
}

export function register(name, email, password) {
  // No role field here on purpose -- new sign-ups always come back as
  // "reviewer" from the backend, no matter what's sent.
  return apiRequest("/auth/register", { method: "POST", body: { name, email, password } });
}
