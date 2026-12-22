// fetch wrapper. Throws NetworkError when the server cannot be reached and
// ApiError for non-2xx responses (message is the API "detail" string).
export class NetworkError extends Error {
  constructor(message = "Cannot reach the server", options) {
    super(message, options);
    this.name = "NetworkError";
  }
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function detailText(body, status) {
  if (body && typeof body.detail === "string") return body.detail;
  if (body && Array.isArray(body.detail)) {
    return body.detail.map((d) => (d && d.msg) || String(d)).join("; ");
  }
  return `Request failed with status ${status}`;
}

export async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (err) {
    throw new NetworkError(undefined, { cause: err });
  }
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) throw new ApiError(response.status, detailText(body, response.status));
  return body;
}

// formData is a FormData with "algorithm" and either "url" or "file".
export function createJob(formData) {
  return request("/api/jobs", { method: "POST", body: formData });
}

export function getJob(id) {
  return request(`/api/jobs/${encodeURIComponent(id)}`);
}
