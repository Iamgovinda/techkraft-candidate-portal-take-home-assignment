import { apiRequest, getApiBaseUrl } from "./client";

export function listCandidates({ status, role_applied, skill, keyword, page, page_size }) {
  return apiRequest("/candidates", {
    params: { status, role_applied, skill, keyword, page, page_size },
  });
}

export function getCandidate(id) {
  return apiRequest(`/candidates/${id}`);
}

export function createCandidate(payload) {
  return apiRequest("/candidates", { method: "POST", body: payload });
}

export function submitScore(candidateId, { category, score, note }) {
  return apiRequest(`/candidates/${candidateId}/scores`, {
    method: "POST",
    body: { category, score, note },
  });
}

export function updateScore(candidateId, scoreId, { category, score, note }) {
  return apiRequest(`/candidates/${candidateId}/scores/${scoreId}`, {
    method: "PATCH",
    body: { category, score, note },
  });
}

export function deleteScore(candidateId, scoreId) {
  return apiRequest(`/candidates/${candidateId}/scores/${scoreId}`, {
    method: "DELETE",
  });
}

export function triggerSummary(candidateId) {
  return apiRequest(`/candidates/${candidateId}/summary`, { method: "POST" });
}

export function updateInternalNotes(candidateId, internal_notes) {
  return apiRequest(`/candidates/${candidateId}/notes`, {
    method: "PATCH",
    body: { internal_notes },
  });
}

export function deleteCandidate(candidateId) {
  return apiRequest(`/candidates/${candidateId}`, { method: "DELETE" });
}

export function streamUrl(candidateId) {
  return `${getApiBaseUrl()}/candidates/${candidateId}/stream`;
}
