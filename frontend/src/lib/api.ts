export interface BackendLiveness {
  status: "ok";
  service: string;
  version: string;
  timestamp: string;
}

export interface ApiProblemError {
  type?: string;
  code?: string;
  title?: string;
  status?: number;
  detail?: string;
  request_id?: string;
  errors?: Array<{ field: string; message: string; type: string }>;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail: string;
  readonly problem?: ApiProblemError;

  constructor(status: number, problem?: ApiProblemError) {
    const detail = problem?.detail ?? problem?.title ?? `Request failed (${status})`;
    super(detail);
    this.name = "ApiClientError";
    this.status = status;
    this.code = problem?.code ?? "request_failed";
    this.detail = detail;
    this.problem = problem;
  }
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  phone_number?: string;
  password: string;
  preferred_ui_locale: "fr" | "en" | "ar" | "ary";
  preferred_ai_locale: "fr" | "en" | "ar" | "ary";
  country: string;
  timezone: string;
}

export interface RegisterResponse {
  user_id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  message: string;
  dev_verification_token?: string | null;
}

export interface LoginResponse {
  status: "authenticated" | "mfa_required";
  csrf_token?: string | null;
  user_id?: string | null;
  active_organization_id?: string | null;
}

export interface MembershipSummary {
  membership_id: string;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  role_slug: string;
  role_name: string;
  all_branches: boolean;
  status: string;
}

export interface AuthMeResponse {
  user: {
    id: string;
    email: string;
    full_name: string;
    phone_number: string | null;
    email_verified: boolean;
    preferred_ui_locale: string;
    preferred_ai_locale: string;
    country: string;
    timezone: string;
    mfa_enabled: boolean;
  };
  active_organization_id: string | null;
  active_role_slug: string | null;
  permissions: string[];
  step_up_active: boolean;
  memberships: MembershipSummary[];
}

export interface OrganizationData {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  business_category: string;
  address: string | null;
  country: string;
  city: string | null;
  currency: string;
  timezone: string;
  reporting_language: string;
  tax_rate_percent: string;
  table_capacity: number;
  equipment_profile: Record<string, string>;
  enabled_modules: Record<string, boolean>;
  onboarding_completed_at: string | null;
  status: string;
  created_at: string;
}

export interface BranchData {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  address: string | null;
  city: string | null;
  country: string;
  phone: string | null;
  timezone: string;
  table_capacity: number;
  is_primary: boolean;
  is_active: boolean;
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  organization_id: string | null;
  branch_id: string | null;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  ip_address: string | null;
  request_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface MfaSetupData {
  secret: string;
  provisioning_uri: string;
  recovery_codes: string[];
}

export type EquipmentChoice = "none" | "basic" | "connected";

export interface EquipmentQuestionnairePayload {
  pos_system: EquipmentChoice;
  cameras: EquipmentChoice;
  barcode_scanner: EquipmentChoice;
  receipt_printer: EquipmentChoice;
  kitchen_display: EquipmentChoice;
  payment_terminal: EquipmentChoice;
  refrigerator_sensors: EquipmentChoice;
  coffee_machines: EquipmentChoice;
  network_equipment: EquipmentChoice;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ??
  "http://localhost:8000/api/v1";

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((part) => part.startsWith("aci_csrf="));
  return match ? decodeURIComponent(match.slice("aci_csrf=".length)) : null;
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = readCsrfCookie();
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    method,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  if (!response.ok) {
    let problem: ApiProblemError | undefined;
    try {
      problem = (await response.json()) as ApiProblemError;
    } catch {
      problem = undefined;
    }
    throw new ApiClientError(response.status, problem);
  }

  return (await response.json()) as T;
}

export async function fetchBackendLiveness(
  signal?: AbortSignal
): Promise<BackendLiveness | null> {
  try {
    return await apiRequest<BackendLiveness>("/health/live", { signal });
  } catch {
    return null;
  }
}

export const registerOwner = (payload: RegisterPayload) =>
  apiRequest<RegisterResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const verifyEmailToken = (token: string) =>
  apiRequest<{ status: string }>("/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
  });

export const loginUser = (payload: {
  email: string;
  password: string;
  mfa_code?: string;
}) =>
  apiRequest<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const logoutUser = () =>
  apiRequest<{ status: string }>("/auth/logout", { method: "POST" });

export const requestPasswordReset = (email: string) =>
  apiRequest<{ message: string; dev_reset_token?: string | null }>(
    "/auth/password-reset/request",
    { method: "POST", body: JSON.stringify({ email }) }
  );

export const confirmPasswordReset = (token: string, new_password: string) =>
  apiRequest<{ status: string }>("/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify({ token, new_password }),
  });

export const setupMfa = () =>
  apiRequest<MfaSetupData>("/auth/mfa/setup", { method: "POST" });

export const confirmMfa = (code: string) =>
  apiRequest<{ status: string }>("/auth/mfa/confirm", {
    method: "POST",
    body: JSON.stringify({ code }),
  });

export const fetchAuthMe = (signal?: AbortSignal) =>
  apiRequest<AuthMeResponse>("/auth/me", { signal });

export const switchOrganization = (organization_id: string) =>
  apiRequest<{ active_organization_id: string }>("/auth/switch-organization", {
    method: "POST",
    body: JSON.stringify({ organization_id }),
  });

export const createOrganization = (payload: {
  name: string;
  business_category: string;
  country: string;
  city?: string;
  address?: string;
  contact_phone?: string;
  currency: string;
  timezone: string;
  reporting_language: "fr" | "en" | "ar" | "ary";
  tax_rate_percent: number;
  table_capacity: number;
  first_branch_name: string;
}) =>
  apiRequest<OrganizationData>("/organizations", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchCurrentOrganization = (signal?: AbortSignal) =>
  apiRequest<OrganizationData>("/organizations/current", { signal });

export const completeOnboarding = (payload: {
  equipment: EquipmentQuestionnairePayload;
  desired_modules: Record<string, boolean>;
}) =>
  apiRequest<OrganizationData>("/organizations/current/onboarding", {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const fetchBranches = (signal?: AbortSignal) =>
  apiRequest<BranchData[]>("/branches", { signal });

export const createBranch = (payload: {
  name: string;
  code: string;
  city?: string;
  address?: string;
  table_capacity: number;
}) =>
  apiRequest<BranchData>("/branches", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchAuditLogs = (limit = 20, signal?: AbortSignal) =>
  apiRequest<AuditLogEntry[]>(`/audit-logs?limit=${limit}`, { signal });
