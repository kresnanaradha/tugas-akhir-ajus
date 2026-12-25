const API_BASE_URL = process.env.EXPO_PUBLIC_API_URL || "http://localhost:5050";

async function api(path, method = "GET", body) {
  const isJson = body !== undefined && !(body instanceof FormData);
  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    credentials: "include",
    headers: isJson ? { "Content-Type": "application/json" } : undefined,
    body: isJson ? JSON.stringify(body) : body,
  }).catch(() => {
    throw new Error("");
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || `Request gagal (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

const enc = encodeURIComponent;
const meeting = (id) => `/meetings/${enc(id)}`;

const changesPlan = async (promise) => {
  const result = await promise;
  if (typeof window !== "undefined") window.dispatchEvent(new Event("notulis:plan-changed"));
  return result;
};

export const register = (email, password, name) => api("/auth/register", "POST", { email, password, name });
export const login = (email, password) => api("/auth/login", "POST", { email, password });
export const forgotPassword = (email) => api("/auth/forgot", "POST", { email });
export const resetPassword = (token, password) => api("/auth/reset", "POST", { token, password });
export const logout = () => api("/auth/logout", "POST");
export const getMe = () => api("/auth/me");
export const deactivateAccount = () => api("/auth/me/deactivate", "POST");
export const updateProfile = (fields) => api("/auth/me", "PATCH", fields);
export const changePassword = (currentPassword, newPassword) =>
  api("/auth/me/password", "POST", { current_password: currentPassword, new_password: newPassword });

export function uploadAudio(file, numSpeakers) {
  const form = new FormData();
  form.append("file", file);
  if (numSpeakers) form.append("num_speakers", numSpeakers);
  return api("/upload", "POST", form);
}
export const startJoinMeeting = (platform, url, numSpeakers) =>
  api(platform === "zoom" ? "/zoom/join" : "/google/join", "POST", { url, num_speakers: numSpeakers || null });
export const getJobStatus = (jobId) => api(`/jobs/${enc(jobId)}`);
export const stopJob = (jobId) => api(`/jobs/${enc(jobId)}/stop`, "POST");

export const listMeetings = () => api("/meetings");
export const getMeeting = (id) => api(meeting(id));
export const updateTranscript = (id, transcript, lineSpeakers, lineTexts) =>
  api(`${meeting(id)}/transcript`, "POST", { transcript, line_speakers: lineSpeakers, line_texts: lineTexts });
export const processMeeting = (id) => api(`${meeting(id)}/process`, "POST");
export const generateShortSummary = (id) => api(`${meeting(id)}/short-summary`, "POST");
export const toggleActionItem = (id, index, done) => api(`${meeting(id)}/action-items/${index}/toggle`, "POST", { done });
export const replaceActionItems = (id, items) => api(`${meeting(id)}/action-items`, "PUT", { items });
export const renameMeeting = (id, title) => api(meeting(id), "PATCH", { title });
export const deleteMeeting = (id) => api(meeting(id), "DELETE");
export const setKnowledgeBase = (id, enabled) => api(`${meeting(id)}/knowledge-base`, "POST", { enabled });
export const shareMeetingWithTeam = (id, enabled) => api(`${meeting(id)}/share-team`, "POST", { enabled });
export const getMeetingExportUrl = (id) => `${API_BASE_URL}${meeting(id)}/export`;
export const getRecordingUrl = (id) => `${API_BASE_URL}${meeting(id)}/recording`;
export const searchKnowledgeBase = (query) => api(`/knowledge-base/search?q=${enc(query)}`);

export const getBillingStatus = () => api("/billing/status");
export const startCheckout = (plan) => api("/billing/checkout", "POST", { plan });
export const cancelPendingCheckout = () => changesPlan(api("/billing/checkout/cancel", "POST"));
export const getSavedCard = () => api("/billing/card");
export const cancelSubscription = () => changesPlan(api("/billing/cancel", "POST"));
export const getTransactions = () => api("/billing/transactions");

export const getAdminStats = () => api("/admin/stats");
export const getAdminWorkers = () => api("/admin/workers");
export const getAdminQueue = () => api("/admin/queue");
export const getAdminExportUrl = () => `${API_BASE_URL}/admin/export`;
export const listUsers = () => api("/admin/users");
export const createUser = ({ name, email, password }) => api("/admin/users", "POST", { name, email, password });
export const updateUser = (id, fields) => api(`/admin/users/${enc(id)}`, "PATCH", fields);
export const resetUserPassword = (id, password) => api(`/admin/users/${enc(id)}/reset-password`, "POST", { password });

export const getReportStats = () => api("/reports/stats");
export const getReportTeam = () => api("/reports/team");
export const getReportActionItems = () => api("/reports/action-items");
export const getReportExportUrl = () => `${API_BASE_URL}/reports/export`;
export const getComparisonAnalysis = (a, b) => api(`/perbandingan/analisis?a=${enc(a)}&b=${enc(b)}`);
export const getComparisonExportUrl = (a, b) => `${API_BASE_URL}/perbandingan/export?a=${enc(a)}&b=${enc(b)}`;

export const getMyTeam = () => api("/teams/me");
export const createTeam = (name) => api("/teams", "POST", { name });
export const renameTeam = (teamId, name) => api(`/teams/${enc(teamId)}`, "PATCH", { name });
export const inviteToTeam = (email) => api("/teams/invite", "POST", { email: email || null });
export const previewTeamInvite = (token) => api(`/teams/invite/${enc(token)}`);
export const joinTeam = (token) => changesPlan(api("/teams/join", "POST", { token }));
export const leaveTeam = () => changesPlan(api("/teams/leave", "POST"));
export const removeTeamMember = (userId) => api(`/teams/members/${enc(userId)}`, "DELETE");
export const updateTeamMemberRole = (userId, role) => api(`/teams/members/${enc(userId)}`, "PATCH", { role });
