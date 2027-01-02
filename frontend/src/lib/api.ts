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
  password_confirm?: string;
  preferred_ui_locale: "fr" | "en" | "ar" | "ary";
  preferred_ai_locale: "fr" | "en" | "ar" | "ary";
  country: string;
  timezone: string;
  website?: string;
}

export interface RegisterResponse {
  user_id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  message: string;
  email_delivery_status?: "sent" | "dev_bypass" | "not_configured" | "failed";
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

export interface OpeningHoursDay {
  open: string;
  close: string;
  closed: boolean;
}

export type OpeningHoursMap = Record<string, OpeningHoursDay>;

export interface OrganizationData {
  id: string;
  name: string;
  slug: string;
  logo_data_url?: string | null;
  daily_report_enabled?: boolean;
  daily_report_email?: string | null;
  daily_report_telegram_enabled?: boolean;
  daily_report_telegram_chat_id?: string | null;
  owner_telegram_username?: string | null;
  description: string | null;
  business_category: string;
  address: string | null;
  country: string;
  city: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  opening_hours?: OpeningHoursMap;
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

export interface ActiveSessionData {
  id: string;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
  last_seen_at: string | null;
  is_current: boolean;
}

export interface DailyReportTopProductData {
  name: string;
  quantity: number;
  revenue: string;
}

export interface DailyReportLowStockItemData {
  name: string;
  current_quantity: string;
  min_stock_level: string;
  unit: string;
}

export interface DailyCafeReportData {
  cafe_name: string;
  cafe_city?: string | null;
  cafe_logo_url?: string | null;
  report_date: string;
  opening_hours_label: string;
  currency: string;
  total_revenue: string;
  orders_count: number;
  average_ticket: string;
  qr_orders_count: number;
  pos_orders_count: number;
  cancelled_orders_count: number;
  top_products: DailyReportTopProductData[];
  reservations_total: number;
  reservations_seated: number;
  reservations_no_show: number;
  reservations_waitlist: number;
  people_entries_today: number;
  peak_occupancy: number;
  avg_counter_wait_seconds: number;
  pending_till_reviews: number;
  low_stock_count: number;
  critical_stock_count: number;
  low_stock_items: DailyReportLowStockItemData[];
  shifts_scheduled: number;
  staff_on_time: number;
  staff_late_or_missing: number;
  new_customers_today: number;
  loyalty_points_awarded: number;
  reviews_today: number;
  average_rating_today?: string | null;
  open_complaints_count: number;
  recommendations_fr: string[];
  recipient_email?: string | null;
  email_delivery_status?: string | null;
  telegram_delivery_status?: string | null;
  html_preview?: string | null;
}

export interface RfmSegmentSummaryData {
  segment_key: "champions" | "loyal_regulars" | "new_customers" | "at_risk" | "hibernating";
  label_fr: string;
  description_fr: string;
  customer_count: number;
  opted_in_count: number;
  total_revenue: string;
  recommended_action_fr: string;
}

export interface SlowMoverPromoSuggestionData {
  product_id: string;
  product_name: string;
  price: string;
  currency: string;
  units_sold_30d: number;
  suggested_discount_pct: number;
  suggested_headline_fr: string;
}

export interface RfmInsightsData {
  total_customers: number;
  opted_in_total: number;
  segments: RfmSegmentSummaryData[];
  slow_mover_suggestions: SlowMoverPromoSuggestionData[];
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

async function fetchApiResponse(
  path: string,
  options: RequestInit,
  accept: string
): Promise<Response> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  headers.set("Accept", accept);
  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  if (options.body && !isFormData && !headers.has("Content-Type")) {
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

  return response;
}

async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetchApiResponse(path, options, "application/json");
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

export const resendVerificationEmail = (email: string) =>
  apiRequest<{
    message: string;
    email_delivery_status?: "sent" | "dev_bypass" | "not_configured" | "failed";
    dev_verification_token?: string | null;
  }>(
    "/auth/verify-email/resend",
    {
      method: "POST",
      body: JSON.stringify({ email }),
    }
  );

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

export const updateMyProfile = (payload: {
  full_name?: string;
  phone_number?: string | null;
  preferred_ui_locale?: "fr" | "en" | "ar" | "ary";
  preferred_ai_locale?: "fr" | "en" | "ar" | "ary";
  timezone?: string;
}) =>
  apiRequest<AuthMeResponse["user"]>("/auth/me", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const changeMyPassword = (payload: {
  current_password: string;
  new_password: string;
  confirm_new_password: string;
  revoke_other_sessions?: boolean;
}) =>
  apiRequest<{ status: string; other_sessions_revoked: number }>("/auth/change-password", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchActiveSessions = (signal?: AbortSignal) =>
  apiRequest<ActiveSessionData[]>("/auth/sessions", { signal });

export const revokeActiveSession = (sessionId: string) =>
  apiRequest<{ status: string }>(`/auth/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });

export const deleteMyAccount = (payload: {
  confirm_password: string;
  confirmation_phrase: string;
  mfa_code?: string;
}) =>
  apiRequest<{ status: "deleted"; message: string; sessions_revoked: number }>(
    "/auth/delete-account",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );

export const switchOrganization = (organization_id: string) =>
  apiRequest<{ active_organization_id: string }>("/auth/switch-organization", {
    method: "POST",
    body: JSON.stringify({ organization_id }),
  });

export const createOrganization = (payload: {
  name: string;
  business_category: string;
  description?: string;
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
  opening_hours?: OpeningHoursMap;
  logo_data_url?: string | null;
}) =>
  apiRequest<OrganizationData>("/organizations", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchCurrentOrganization = (signal?: AbortSignal) =>
  apiRequest<OrganizationData>("/organizations/current", { signal });

export const updateCurrentOrganization = (payload: {
  name?: string;
  description?: string | null;
  city?: string | null;
  address?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  opening_hours?: OpeningHoursMap;
  timezone?: string;
  reporting_language?: "fr" | "en" | "ar" | "ary";
  logo_data_url?: string | null;
  daily_report_enabled?: boolean;
  daily_report_email?: string | null;
  daily_report_telegram_enabled?: boolean;
  daily_report_telegram_chat_id?: string | null;
  owner_telegram_username?: string | null;
}) =>
  apiRequest<OrganizationData>("/organizations/current", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const completeOnboarding = (payload: {
  equipment: EquipmentQuestionnairePayload;
  desired_modules: Record<string, boolean>;
  opening_hours?: OpeningHoursMap;
}) =>
  apiRequest<OrganizationData>("/organizations/current/onboarding", {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const fetchDailyReportPreview = (reportDate?: string, signal?: AbortSignal) => {
  const qs = reportDate ? `?report_date=${encodeURIComponent(reportDate)}` : "";
  return apiRequest<DailyCafeReportData>(`/analytics/daily-report/preview${qs}`, { signal });
};

export const sendDailyReportEmailNow = (reportDate?: string) => {
  const qs = reportDate ? `?report_date=${encodeURIComponent(reportDate)}` : "";
  return apiRequest<DailyCafeReportData>(`/analytics/daily-report/send${qs}`, {
    method: "POST",
  });
};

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

export interface RoleData {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  is_system: boolean;
  permissions: string[];
}

export interface EmployeeData {
  id: string;
  organization_id: string;
  branch_id: string | null;
  user_id: string | null;
  membership_id: string | null;
  employee_code: string;
  full_name: string;
  job_title: string;
  department: string | null;
  email: string | null;
  phone_number: string | null;
  photo_file_id: string | null;
  has_login_account: boolean;
  role_slug: string | null;
  role_name: string | null;
  membership_status: string | null;
  start_date: string | null;
  employment_status: string;
  schedule: Record<string, unknown>;
  employment_notes: string | null;
  terminated_at: string | null;
  removed_at: string | null;
  created_at: string;
}

export interface InvitationData {
  id: string;
  organization_id: string;
  branch_id: string | null;
  employee_profile_id: string | null;
  email: string;
  role_slug: string;
  role_name: string;
  all_branches: boolean;
  allowed_branch_ids: string[];
  status: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
  dev_invitation_token?: string | null;
}

export type RemovalReasonCode =
  | "end_of_employment"
  | "resignation"
  | "contract_termination"
  | "account_no_longer_needed"
  | "branch_transfer"
  | "security_concern"
  | "other";

export interface EmployeeRemovalRecordData {
  id: string;
  organization_id: string;
  branch_id: string | null;
  employee_profile_id: string;
  employee_full_name: string | null;
  employee_code: string | null;
  target_user_id: string | null;
  acting_user_id: string;
  acting_user_name: string | null;
  action_type: string;
  reason_code: string;
  justification_text: string;
  previous_employment_status: string;
  new_employment_status: string;
  previous_membership_status: string | null;
  new_membership_status: string | null;
  revoked_sessions_count: number;
  revoked_invitations_count: number;
  global_user_preserved: boolean;
  notification_dispatched: boolean;
  step_up_verified: boolean;
  request_id: string | null;
  created_at: string;
}

export interface EmployeeRemoveResponseData {
  status: "removed";
  message: string;
  removal_record: EmployeeRemovalRecordData;
}

export const fetchAuditLogs = (limit = 20, signal?: AbortSignal) =>
  apiRequest<AuditLogEntry[]>(`/audit-logs?limit=${limit}`, { signal });

export const fetchRoles = (signal?: AbortSignal) =>
  apiRequest<RoleData[]>("/roles", { signal });

export const fetchEmployees = (signal?: AbortSignal) =>
  apiRequest<EmployeeData[]>("/employees", { signal });

export const createEmployee = (payload: {
  employee_code: string;
  full_name: string;
  job_title: string;
  department?: string;
  email?: string;
  phone_number?: string;
  branch_id?: string | null;
  start_date?: string | null;
  schedule?: Record<string, unknown>;
  employment_notes?: string;
}) =>
  apiRequest<EmployeeData>("/employees", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateEmployee = (
  employeeId: string,
  payload: {
    full_name?: string;
    job_title?: string;
    department?: string | null;
    email?: string | null;
    phone_number?: string | null;
    branch_id?: string | null;
    schedule?: Record<string, unknown>;
    employment_notes?: string | null;
  }
) =>
  apiRequest<EmployeeData>(`/employees/${employeeId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const suspendEmployee = (employeeId: string) =>
  apiRequest<EmployeeData>(`/employees/${employeeId}/suspend`, { method: "POST" });

export const reactivateEmployee = (employeeId: string) =>
  apiRequest<EmployeeData>(`/employees/${employeeId}/reactivate`, { method: "POST" });

export const removeEmployee = (
  employeeId: string,
  payload: {
    reason_code: RemovalReasonCode;
    justification: string;
    confirmed: boolean;
    confirm_password?: string;
    confirm_mfa_code?: string;
  }
) =>
  apiRequest<EmployeeRemoveResponseData>(`/employees/${employeeId}/remove`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchRemovalHistory = (limit = 50, signal?: AbortSignal) =>
  apiRequest<EmployeeRemovalRecordData[]>(`/employees/removal-history?limit=${limit}`, {
    signal,
  });

export const fetchInvitations = (signal?: AbortSignal) =>
  apiRequest<InvitationData[]>("/invitations", { signal });

export const createInvitation = (payload: {
  email: string;
  role_slug: string;
  employee_profile_id?: string | null;
  branch_id?: string | null;
  all_branches: boolean;
  allowed_branch_ids?: string[];
  expires_in_hours?: number;
}) =>
  apiRequest<InvitationData>("/invitations", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const revokeInvitation = (invitationId: string) =>
  apiRequest<{ status: string }>(`/invitations/${invitationId}`, { method: "DELETE" });

export const acceptInvitation = (token: string) =>
  apiRequest<{
    organization_id: string;
    membership_id: string;
    role_slug: string;
    employee_profile_id: string | null;
    status: "accepted";
  }>("/invitations/accept", {
    method: "POST",
    body: JSON.stringify({ token }),
  });

export async function uploadEmployeePhoto(
  employeeId: string,
  file: File
): Promise<EmployeeData> {
  const form = new FormData();
  form.append("file", file);
  const headers = new Headers();
  const csrf = readCsrfCookie();
  if (csrf) headers.set("X-CSRF-Token", csrf);

  const response = await fetch(`${API_BASE}/employees/${employeeId}/photo`, {
    method: "POST",
    body: form,
    headers,
    credentials: "include",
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
  return (await response.json()) as EmployeeData;
}

// ---------------------------------------------------------------------------
// Phase 4: Cafe Operations & Public Digital Menu / QR Ordering
// ---------------------------------------------------------------------------

export interface CategoryData {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string | null;
  display_order: number;
  is_active: boolean;
}

export interface PriceModifierInput {
  name: string;
  price_delta: number;
}

export interface ProductData {
  id: string;
  organization_id: string;
  category_id: string | null;
  sku: string;
  name: string;
  description: string | null;
  price: string;
  currency: string;
  image_url: string | null;
  ingredients: string[];
  allergens: string[];
  variants: Array<{ name: string; price_delta: string }>;
  options: Array<{ name: string; price_delta: string }>;
  preparation_notes: string | null;
  promotion_label: string | null;
  promotion_price: string | null;
  is_available: boolean;
  branch_availability: Record<string, boolean>;
  display_order: number;
}

export interface CsvImportReport {
  created_count: number;
  updated_count: number;
  error_count: number;
  errors: Array<{ row_number: number; sku: string | null; error: string }>;
}

export type TableStatus =
  | "available"
  | "occupied"
  | "reserved"
  | "needs_cleaning"
  | "out_of_service";

export interface TableData {
  id: string;
  organization_id: string;
  branch_id: string;
  table_number: string;
  capacity: number;
  zone: string;
  status: TableStatus;
  pos_x: number;
  pos_y: number;
  notes: string | null;
  is_active: boolean;
}

export interface QRCodeData {
  id: string;
  organization_id: string;
  branch_id: string;
  table_id: string | null;
  label: string;
  order_mode: "dine_in" | "takeaway" | "delivery";
  public_code: string;
  is_active: boolean;
  scan_count: number;
  created_at: string;
}

export interface OrderItemData {
  id: string;
  product_id: string | null;
  product_name_snapshot: string;
  unit_price: string;
  quantity: number;
  selected_variant: string | null;
  selected_options: string[];
  item_notes: string | null;
  line_total: string;
}

export interface OrderData {
  id: string;
  organization_id: string;
  branch_id: string;
  table_id: string | null;
  table_number?: string | null;
  order_number: string;
  order_mode: string;
  source: string;
  status: string;
  payment_method: string;
  payment_status: string;
  customer_name: string | null;
  customer_notes: string | null;
  subtotal_amount: string;
  tax_amount: string;
  total_amount: string;
  currency: string;
  items: OrderItemData[];
  created_at: string;
  updated_at: string;
}

export interface ReservationData {
  id: string;
  organization_id: string;
  branch_id: string;
  table_id: string | null;
  table_number?: string | null;
  customer_name: string;
  customer_phone: string | null;
  customer_email: string | null;
  party_size: number;
  reserved_for: string;
  status: string;
  is_waitlist: boolean;
  special_requests: string | null;
  confirmation_code: string;
  created_at: string;
}

export interface ReservationLateAlertData {
  status: string;
  alert_message_fr: string;
  telegram_url?: string | null;
  telegram_api_sent?: boolean;
  whatsapp_url: string | null;
}

export interface PublicOfferSummaryData {
  id: string;
  name: string;
  headline: string;
  message_body: string;
  promo_code: string | null;
  discount_percent: string | null;
  target_segment: string;
  starts_at: string | null;
  ends_at: string | null;
  conditions_note: string | null;
}

export interface PublicMenuData {
  cafe: {
    name: string;
    slug: string;
    logo_url?: string | null;
    description: string | null;
    city: string | null;
    currency: string;
    opening_hours: Record<string, unknown>;
    is_open_now?: boolean;
    today_hours_label?: string | null;
    status_label_fr?: string | null;
    qr_code?: string | null;
    qr_label: string | null;
    order_mode: string | null;
    table_number: string | null;
    available_tables?: string[];
    loyalty_enabled?: boolean;
  };
  categories: CategoryData[];
  products: ProductData[];
  active_offers?: PublicOfferSummaryData[];
}

export interface PublicLoyaltyLookupData {
  found: boolean;
  customer_display_name: string | null;
  loyalty_tier: string | null;
  loyalty_points: number;
  visits_count: number;
  discount_percent: number;
  offer_segments?: string[];
  perk_label: string | null;
}

export interface PublicOrderCreatedData {
  order_number: string;
  status: string;
  order_mode: string;
  table_number?: string | null;
  subtotal_amount: string;
  discount_amount?: string;
  applied_offer_name?: string | null;
  applied_discount_percent?: number;
  tax_amount: string;
  total_amount: string;
  currency: string;
  tracking_token: string;
  loyalty_applied?: boolean;
  loyalty_tier?: string | null;
  points_earned?: number;
  new_points_balance?: number | null;
  items: OrderItemData[];
  created_at: string;
}

export interface PublicOrderTrackingData {
  order_number: string;
  status: string;
  order_mode: string;
  table_number?: string | null;
  payment_status: string;
  subtotal_amount: string;
  tax_amount: string;
  total_amount: string;
  currency: string;
  items: OrderItemData[];
  created_at: string;
  updated_at: string;
}

export const fetchCategories = (signal?: AbortSignal) =>
  apiRequest<CategoryData[]>("/categories", { signal });

export const createCategory = (payload: {
  name: string;
  description?: string;
  display_order?: number;
}) =>
  apiRequest<CategoryData>("/categories", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateCategory = (
  categoryId: string,
  payload: {
    name?: string;
    description?: string | null;
    display_order?: number;
    is_active?: boolean;
  }
) =>
  apiRequest<CategoryData>(`/categories/${categoryId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export interface DeleteResourceData {
  status: string;
  resource_type: string;
  resource_id: string;
  message: string;
}

export interface AiMenuCategoryDraft {
  name: string;
  description?: string | null;
  display_order?: number;
  ai_generated?: boolean;
}

export interface AiMenuProductDraft {
  name: string;
  category_name: string;
  price: string | number;
  currency?: string;
  sku?: string | null;
  description?: string | null;
  ingredients: string[];
  allergens: string[];
  preparation_notes?: string | null;
  promotion_label?: string | null;
  promotion_price?: string | number | null;
  ai_enriched_fields: string[];
  needs_review_fields?: string[];
  confidence?: number;
}

export interface AiMenuImportExtractData {
  source_format: string;
  source_filename: string;
  provider_used: string;
  model_used: string;
  detected_language: string;
  summary_fr: string;
  categories: AiMenuCategoryDraft[];
  products: AiMenuProductDraft[];
  ai_enriched_count: number;
  applied: boolean;
  categories_created: number;
  categories_updated: number;
  products_created: number;
  products_updated: number;
  stock_links_created: number;
}

export interface AiMenuImportApplyData {
  categories_created: number;
  categories_updated: number;
  products_created: number;
  products_updated: number;
  stock_links_created: number;
  summary_fr: string;
}

export const deleteCategory = (categoryId: string) =>
  apiRequest<DeleteResourceData>(`/categories/${categoryId}`, {
    method: "DELETE",
  });

export const fetchProducts = (signal?: AbortSignal) =>
  apiRequest<ProductData[]>("/products", { signal });

export const createProduct = (payload: {
  sku: string;
  name: string;
  category_id?: string | null;
  description?: string;
  price: number;
  currency?: string;
  image_url?: string | null;
  allergens?: string[];
  ingredients?: string[];
  preparation_notes?: string | null;
  promotion_label?: string | null;
  promotion_price?: number | null;
  variants?: PriceModifierInput[];
  options?: PriceModifierInput[];
}) =>
  apiRequest<ProductData>("/products", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateProduct = (
  productId: string,
  payload: {
    category_id?: string | null;
    name?: string;
    description?: string | null;
    price?: number;
    image_url?: string | null;
    ingredients?: string[];
    allergens?: string[];
    preparation_notes?: string | null;
    promotion_label?: string | null;
    promotion_price?: number | null;
    variants?: PriceModifierInput[];
    options?: PriceModifierInput[];
    is_available?: boolean;
    display_order?: number;
  }
) =>
  apiRequest<ProductData>(`/products/${productId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const toggleProductAvailability = (productId: string, is_available: boolean) =>
  apiRequest<ProductData>(`/products/${productId}`, {
    method: "PATCH",
    body: JSON.stringify({ is_available }),
  });

export const deleteProduct = (productId: string) =>
  apiRequest<DeleteResourceData>(`/products/${productId}`, {
    method: "DELETE",
  });

export async function aiImportMenuDocument(params: {
  file?: File | null;
  rawText?: string;
  autoApply?: boolean;
  overwriteExisting?: boolean;
}): Promise<AiMenuImportExtractData> {
  const form = new FormData();
  if (params.file) form.append("file", params.file);
  if (params.rawText?.trim()) form.append("raw_text", params.rawText.trim());
  form.append("auto_apply", String(Boolean(params.autoApply)));
  form.append("overwrite_existing", String(params.overwriteExisting ?? true));
  const headers = new Headers();
  const csrf = readCsrfCookie();
  if (csrf) headers.set("X-CSRF-Token", csrf);

  const response = await fetch(`${API_BASE}/operations/menu/ai-import`, {
    method: "POST",
    body: form,
    headers,
    credentials: "include",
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
  return (await response.json()) as AiMenuImportExtractData;
}

export const applyAiMenuImport = (payload: {
  categories: AiMenuCategoryDraft[];
  products: AiMenuProductDraft[];
  overwrite_existing?: boolean;
  auto_link_stock?: boolean;
}) =>
  apiRequest<AiMenuImportApplyData>("/operations/menu/ai-import/apply", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export async function importProductsCsv(file: File): Promise<CsvImportReport> {
  const form = new FormData();
  form.append("file", file);
  const headers = new Headers();
  const csrf = readCsrfCookie();
  if (csrf) headers.set("X-CSRF-Token", csrf);

  const response = await fetch(`${API_BASE}/products/import-csv`, {
    method: "POST",
    body: form,
    headers,
    credentials: "include",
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
  return (await response.json()) as CsvImportReport;
}

export interface PosSalesImportReport {
  dry_run: boolean;
  ready: number;
  imported: number;
  duplicates: number;
  rejected: number;
  errors: { row: number; sale_id: string; detail: string }[];
}

export function importPosSalesCsv(
  file: File,
  branchId: string,
  registerRef: string,
  dryRun: boolean
) {
  const form = new FormData();
  form.set("file", file);
  form.set("branch_id", branchId);
  form.set("register_ref", registerRef);
  form.set("dry_run", String(dryRun));
  return apiRequest<PosSalesImportReport>("/pos/sales/import", { method: "POST", body: form });
}

export const fetchTables = (signal?: AbortSignal) =>
  apiRequest<TableData[]>("/tables", { signal });

export const createTable = (payload: {
  branch_id: string;
  table_number: string;
  capacity: number;
  zone: string;
  pos_x?: number;
  pos_y?: number;
  notes?: string | null;
}) =>
  apiRequest<TableData>("/tables", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateTable = (
  tableId: string,
  payload: {
    table_number?: string;
    capacity?: number;
    zone?: string;
    status?: TableStatus;
    pos_x?: number;
    pos_y?: number;
    notes?: string | null;
    is_active?: boolean;
  }
) =>
  apiRequest<TableData>(`/tables/${tableId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const updateTableStatus = (tableId: string, status: TableStatus) =>
  apiRequest<TableData>(`/tables/${tableId}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });

export const deleteTable = (tableId: string) =>
  apiRequest<DeleteResourceData>(`/tables/${tableId}`, {
    method: "DELETE",
  });

export const fetchQrCodes = (signal?: AbortSignal) =>
  apiRequest<QRCodeData[]>("/qr-codes", { signal });

export const createQrCode = (payload: {
  branch_id: string;
  table_id?: string | null;
  label: string;
  order_mode: "dine_in" | "takeaway" | "delivery";
}) =>
  apiRequest<QRCodeData>("/qr-codes", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const batchGenerateQrCodes = (payload: {
  branch_id: string;
  include_takeaway?: boolean;
  regenerate_existing?: boolean;
}) =>
  apiRequest<{ created_count: number; skipped_count: number; qr_codes: QRCodeData[] }>(
    "/qr-codes/batch-generate",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );

export const toggleQrCodeActive = (qrId: string, is_active: boolean) =>
  apiRequest<QRCodeData>(`/qr-codes/${qrId}`, {
    method: "PATCH",
    body: JSON.stringify({ is_active }),
  });

export const deleteQrCode = (qrId: string) =>
  apiRequest<DeleteResourceData>(`/qr-codes/${qrId}`, {
    method: "DELETE",
  });

export const fetchOrders = (signal?: AbortSignal) =>
  apiRequest<OrderData[]>("/orders", { signal });

export const updateOrderStatus = (
  orderId: string,
  status: string,
  payment_status?: string
) =>
  apiRequest<OrderData>(`/orders/${orderId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status, payment_status }),
  });

export const fetchReservations = (signal?: AbortSignal) =>
  apiRequest<ReservationData[]>("/reservations", { signal });

export const createReservation = (payload: {
  branch_id: string;
  table_id?: string | null;
  customer_name: string;
  customer_phone?: string;
  party_size: number;
  reserved_for: string;
  is_waitlist: boolean;
  special_requests?: string;
}) =>
  apiRequest<ReservationData>("/reservations", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateReservationStatus = (
  reservationId: string,
  payload: {
    customer_name?: string;
    customer_phone?: string | null;
    party_size?: number;
    reserved_for?: string;
    status?: string;
    table_id?: string | null;
    is_waitlist?: boolean;
    special_requests?: string | null;
  }
) =>
  apiRequest<ReservationData>(`/reservations/${reservationId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const deleteReservation = (reservationId: string) =>
  apiRequest<DeleteResourceData>(`/reservations/${reservationId}`, {
    method: "DELETE",
  });

export const alertLateReservation = (reservationId: string) =>
  apiRequest<ReservationLateAlertData>(`/reservations/${reservationId}/alert-late`, {
    method: "POST",
  });

export const fetchPublicMenu = (
  slug: string,
  qrCode?: string | null,
  signal?: AbortSignal,
  tableParam?: string | null
) => {
  const params = new URLSearchParams();
  if (qrCode) params.set("qr_code", qrCode);
  if (tableParam) params.set("table", tableParam);
  const query = params.toString() ? `?${params.toString()}` : "";
  return apiRequest<PublicMenuData>(`/public/menu/${encodeURIComponent(slug)}${query}`, {
    signal,
  });
};

export const lookupPublicLoyalty = (slug: string, identifier: string) =>
  apiRequest<PublicLoyaltyLookupData>(
    `/public/menu/${encodeURIComponent(slug)}/loyalty-lookup`,
    {
      method: "POST",
      body: JSON.stringify({ identifier }),
    }
  );

export const placePublicQrOrder = (payload: {
  qr_code?: string | null;
  org_slug?: string | null;
  table_number?: string | null;
  order_mode?: "dine_in" | "takeaway" | "delivery";
  payment_method: "pay_at_counter" | "card_terminal" | "online_pending";
  customer_name?: string;
  customer_notes?: string;
  loyalty_identifier?: string;
  join_loyalty?: boolean;
  promo_code?: string;
  items: Array<{
    product_id: string;
    quantity: number;
    selected_variant?: string;
    selected_options?: string[];
    item_notes?: string;
  }>;
}) =>
  apiRequest<PublicOrderCreatedData>("/public/orders", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const trackPublicOrder = (trackingToken: string, signal?: AbortSignal) =>
  apiRequest<PublicOrderTrackingData>(
    `/public/orders/${encodeURIComponent(trackingToken)}`,
    { signal }
  );

export const createPublicReservation = (
  slug: string,
  payload: {
    customer_name: string;
    customer_phone?: string;
    party_size: number;
    reserved_for: string;
    special_requests?: string;
  }
) =>
  apiRequest<{
    confirmation_code: string;
    status: string;
    party_size: number;
    reserved_for: string;
  }>(`/public/reservations/${encodeURIComponent(slug)}`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

// ---------------------------------------------------------------------------
// Phase 5 — Inventory, Suppliers, Procurement & Restricted Supplier Portal
// ---------------------------------------------------------------------------

export interface InventoryItemData {
  id: string;
  organization_id: string;
  branch_id: string;
  linked_product_id: string | null;
  preferred_supplier_id: string | null;
  sku: string;
  name: string;
  category: string;
  item_type: string;
  unit: string;
  current_quantity: string;
  min_stock_level: string;
  reorder_quantity: string;
  unit_cost: string;
  currency: string;
  expiration_date: string | null;
  storage_location: string | null;
  is_active: boolean;
  is_low_stock: boolean;
  is_expiring_soon: boolean;
  is_expired: boolean;
}

export interface StockMovementData {
  id: string;
  organization_id: string;
  branch_id: string;
  inventory_item_id: string;
  movement_type: string;
  quantity_delta: string;
  quantity_before: string;
  quantity_after: string;
  unit_cost_snapshot: string;
  reason: string | null;
  reference_type: string | null;
  reference_id: string | null;
  related_branch_id: string | null;
  unusual_change_flag: boolean;
  created_at: string;
}

export interface InventoryAlertsData {
  low_stock_count: number;
  expiring_soon_count: number;
  unusual_change_count: number;
  alerts: Array<{
    alert_type: "low_stock" | "expiring_soon" | "expired" | "unusual_change";
    severity: "warning" | "critical";
    inventory_item_id: string;
    branch_id: string;
    item_name: string;
    sku: string;
    detail: string;
    created_at: string;
  }>;
}

export interface SupplierData {
  id: string;
  organization_id: string;
  supplier_code: string;
  company_name: string;
  contact_name: string | null;
  email: string | null;
  phone_number: string | null;
  address: string | null;
  city: string | null;
  tax_identifier: string | null;
  payment_terms: string;
  currency: string;
  notes: string | null;
  portal_enabled: boolean;
  is_active: boolean;
  created_at: string;
}

export interface SupplierPortalAccessData {
  id: string;
  supplier_id: string;
  user_id: string | null;
  contact_email: string;
  contact_name: string | null;
  cafe_display_name: string;
  status: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  dev_invitation_token: string | null;
}

export interface SupplierPortalRelationshipData {
  access_id: string;
  supplier_id: string;
  cafe_display_name: string;
  company_name: string;
  supplier_code: string;
  currency: string;
  payment_terms: string;
}

export interface SupplierCatalogueItemData {
  id: string;
  supplier_id: string;
  inventory_item_id: string | null;
  supplier_sku: string;
  item_name: string;
  unit: string;
  unit_price: string;
  currency: string;
  min_order_quantity: string;
  lead_time_days: number;
  is_available: boolean;
  notes: string | null;
  updated_at: string;
}

export interface PurchaseOrderItemData {
  id: string;
  inventory_item_id: string | null;
  supplier_catalogue_item_id: string | null;
  item_name: string;
  unit: string;
  quantity_ordered: string;
  quantity_received: string;
  unit_price: string;
  line_total: string;
}

export interface PurchaseOrderData {
  id: string;
  organization_id: string;
  branch_id: string;
  supplier_id: string;
  po_number: string;
  status: string;
  expected_delivery_date: string | null;
  notes: string | null;
  subtotal_amount: string;
  tax_amount: string;
  total_amount: string;
  currency: string;
  approved_at: string | null;
  approval_notes: string | null;
  supplier_confirmed_at: string | null;
  received_at: string | null;
  items: PurchaseOrderItemData[];
  created_at: string;
}

export interface DeliveryData {
  id: string;
  branch_id: string;
  supplier_id: string;
  purchase_order_id: string;
  tracking_reference: string | null;
  carrier_name: string | null;
  status: string;
  estimated_arrival: string | null;
  delivered_at: string | null;
  delivery_notes: string | null;
  updated_by_actor_type: string;
  updated_at: string;
}

export interface SupplierInvoiceData {
  id: string;
  supplier_id: string;
  purchase_order_id: string | null;
  invoice_number: string;
  issue_date: string;
  due_date: string | null;
  amount: string;
  currency: string;
  status: string;
  file_id: string | null;
  notes: string | null;
  submitted_by_actor_type: string;
  created_at: string;
}

export interface SupplierMessageData {
  id: string;
  supplier_id: string;
  purchase_order_id: string | null;
  sender_type: string;
  sender_name: string;
  body: string;
  created_at: string;
}

// Cafe-side Inventory, Suppliers & Procurement API
export const fetchInventoryItems = (branchId?: string, signal?: AbortSignal) =>
  apiRequest<InventoryItemData[]>(
    branchId
      ? `/inventory/items?branch_id=${encodeURIComponent(branchId)}`
      : "/inventory/items",
    { signal }
  );

export const createInventoryItem = (payload: {
  branch_id: string;
  sku: string;
  name: string;
  category: string;
  item_type?: string;
  unit: string;
  initial_quantity: string;
  min_stock_level: string;
  reorder_quantity?: string;
  unit_cost: string;
  expiration_date?: string | null;
  storage_location?: string | null;
  linked_product_id?: string | null;
  preferred_supplier_id?: string | null;
}) =>
  apiRequest<InventoryItemData>("/inventory/items", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const deleteInventoryItem = (itemId: string) =>
  apiRequest<DeleteResourceData>(`/inventory/items/${itemId}`, {
    method: "DELETE",
  });

export const fetchStockMovements = (limit = 40, signal?: AbortSignal) =>
  apiRequest<StockMovementData[]>(`/inventory/movements?limit=${limit}`, { signal });

export const recordStockMovement = (payload: {
  inventory_item_id: string;
  movement_type: "adjustment" | "waste" | "sale_consumption" | "initial_stock";
  quantity_delta: string;
  reason: string;
}) =>
  apiRequest<StockMovementData>("/inventory/movements", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const transferStockBetweenBranches = (payload: {
  source_inventory_item_id: string;
  destination_branch_id: string;
  quantity: string;
  reason: string;
}) =>
  apiRequest<StockMovementData[]>("/inventory/transfers", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchInventoryAlerts = (signal?: AbortSignal) =>
  apiRequest<InventoryAlertsData>("/inventory/alerts", { signal });

export const fetchSuppliers = (signal?: AbortSignal) =>
  apiRequest<SupplierData[]>("/suppliers", { signal });

export const createSupplier = (payload: {
  supplier_code: string;
  company_name: string;
  contact_name?: string;
  email?: string;
  phone_number?: string;
  city?: string;
  payment_terms?: string;
  portal_enabled?: boolean;
}) =>
  apiRequest<SupplierData>("/suppliers", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const inviteSupplierPortal = (
  supplierId: string,
  payload: { contact_email: string; contact_name?: string }
) =>
  apiRequest<SupplierPortalAccessData>(`/suppliers/${supplierId}/portal-invitations`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchSupplierCatalogue = (supplierId: string, signal?: AbortSignal) =>
  apiRequest<SupplierCatalogueItemData[]>(`/suppliers/${supplierId}/catalogue`, { signal });

export const createSupplierCatalogueItem = (
  supplierId: string,
  payload: {
    supplier_sku: string;
    item_name: string;
    unit: string;
    unit_price: string;
    min_order_quantity?: string;
    lead_time_days?: number;
    inventory_item_id?: string | null;
  }
) =>
  apiRequest<SupplierCatalogueItemData>(`/suppliers/${supplierId}/catalogue`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchPurchaseOrders = (signal?: AbortSignal) =>
  apiRequest<PurchaseOrderData[]>("/purchase-orders", { signal });

export const createPurchaseOrder = (payload: {
  branch_id: string;
  supplier_id: string;
  expected_delivery_date?: string | null;
  notes?: string;
  submit_for_approval?: boolean;
  items: Array<{
    inventory_item_id?: string | null;
    supplier_catalogue_item_id?: string | null;
    item_name: string;
    unit: string;
    quantity_ordered: string;
    unit_price?: string;
  }>;
}) =>
  apiRequest<PurchaseOrderData>("/purchase-orders", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const decidePurchaseOrder = (
  poId: string,
  payload: { decision: "approve" | "reject"; approval_notes?: string }
) =>
  apiRequest<PurchaseOrderData>(`/purchase-orders/${poId}/decision`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const confirmPurchaseOrderManually = (poId: string) =>
  apiRequest<PurchaseOrderData>(`/purchase-orders/${poId}/confirm-manual`, {
    method: "POST",
  });

export interface PurchaseOrderReceiptLine {
  purchase_order_item_id: string;
  quantity_received_now: string;
  quantity_received_before?: string;
}

export const receivePurchaseOrderGoods = (
  poId: string,
  payload: {
    notes?: string;
    invoice_reviewed?: true;
    items: PurchaseOrderReceiptLine[];
  }
) =>
  apiRequest<PurchaseOrderData>(`/purchase-orders/${poId}/receive`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export interface SupplierInvoiceExtractionData {
  supplier_name: string | null;
  invoice_number: string | null;
  date: string | null;
  confidence: number;
  requires_human_review: true;
  purchase_order_id: string | null;
  supplier_matches_purchase_order: boolean | null;
  items: Array<{
    name: string | null;
    quantity: string | null;
    unit: string | null;
    unit_price: string | null;
  }>;
  receipt_draft: PurchaseOrderReceiptLine[];
}

export function extractSupplierInvoice(file: File, poId: string, signal?: AbortSignal) {
  const body = new FormData();
  body.set("file", file);
  const query = new URLSearchParams({ purchase_order_id: poId });
  return apiRequest<SupplierInvoiceExtractionData>(`/inventory/invoices/extract?${query}`, {
    method: "POST",
    body,
    signal,
  });
}

export const fetchDeliveries = (signal?: AbortSignal) =>
  apiRequest<DeliveryData[]>("/deliveries", { signal });

export const fetchSupplierInvoices = (signal?: AbortSignal) =>
  apiRequest<SupplierInvoiceData[]>("/supplier-invoices", { signal });

export const updateSupplierInvoiceStatus = (
  invoiceId: string,
  payload: { status: "submitted" | "verified" | "paid" | "disputed"; notes?: string }
) =>
  apiRequest<SupplierInvoiceData>(`/supplier-invoices/${invoiceId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const getCafeInvoiceFileUrl = (invoiceId: string) =>
  `${API_BASE}/supplier-invoices/${invoiceId}/file`;

// Restricted Supplier Portal API
export const acceptSupplierPortalInvite = (token: string) =>
  apiRequest<SupplierPortalRelationshipData>("/supplier-portal/invitations/accept", {
    method: "POST",
    body: JSON.stringify({ token }),
  });

export const fetchSupplierPortalRelationships = (signal?: AbortSignal) =>
  apiRequest<SupplierPortalRelationshipData[]>("/supplier-portal/relationships", { signal });

export const fetchPortalCatalogue = (supplierId: string, signal?: AbortSignal) =>
  apiRequest<SupplierCatalogueItemData[]>(`/supplier-portal/${supplierId}/catalogue`, {
    signal,
  });

export const createPortalCatalogueItem = (
  supplierId: string,
  payload: {
    supplier_sku: string;
    item_name: string;
    unit: string;
    unit_price: string;
    min_order_quantity?: string;
    lead_time_days?: number;
  }
) =>
  apiRequest<SupplierCatalogueItemData>(`/supplier-portal/${supplierId}/catalogue`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchPortalPurchaseOrders = (supplierId: string, signal?: AbortSignal) =>
  apiRequest<PurchaseOrderData[]>(`/supplier-portal/${supplierId}/purchase-orders`, { signal });

export const confirmPortalPurchaseOrder = (supplierId: string, poId: string) =>
  apiRequest<PurchaseOrderData>(
    `/supplier-portal/${supplierId}/purchase-orders/${poId}/confirm`,
    { method: "POST" }
  );

export const updatePortalDelivery = (
  supplierId: string,
  poId: string,
  payload: {
    tracking_reference?: string;
    carrier_name?: string;
    status: "scheduled" | "dispatched" | "in_transit" | "delivered" | "issue_reported";
    delivery_notes?: string;
  }
) =>
  apiRequest<DeliveryData>(`/supplier-portal/${supplierId}/purchase-orders/${poId}/delivery`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const fetchPortalInvoices = (supplierId: string, signal?: AbortSignal) =>
  apiRequest<SupplierInvoiceData[]>(`/supplier-portal/${supplierId}/invoices`, { signal });

export const submitPortalInvoice = (
  supplierId: string,
  payload: {
    purchase_order_id?: string | null;
    invoice_number: string;
    issue_date: string;
    amount: string;
    currency?: string;
    notes?: string;
  }
) =>
  apiRequest<SupplierInvoiceData>(`/supplier-portal/${supplierId}/invoices`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export async function uploadPortalInvoiceFile(
  supplierId: string,
  invoiceId: string,
  file: File
): Promise<SupplierInvoiceData> {
  const form = new FormData();
  form.append("file", file);
  const csrf = readCsrfCookie();
  const res = await fetch(
    `${API_BASE}/supplier-portal/${supplierId}/invoices/${invoiceId}/file`,
    {
      method: "POST",
      credentials: "include",
      headers: csrf ? { "X-CSRF-Token": csrf } : {},
      body: form,
    }
  );
  const data: unknown = await res.json();
  if (!res.ok) {
    throw new ApiClientError(res.status, data as ApiProblemError);
  }
  return data as SupplierInvoiceData;
}

export const fetchPortalMessages = (supplierId: string, signal?: AbortSignal) =>
  apiRequest<SupplierMessageData[]>(`/supplier-portal/${supplierId}/messages`, { signal });

export const sendPortalMessage = (
  supplierId: string,
  payload: { purchase_order_id?: string | null; body: string }
) =>
  apiRequest<SupplierMessageData>(`/supplier-portal/${supplierId}/messages`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

// ---------------------------------------------------------------------------
// Phase 6 — Workforce Scheduling, Attendance, Tasks, Handovers & Equipment
// ---------------------------------------------------------------------------

export interface WorkforceShiftData {
  id: string;
  organization_id: string;
  branch_id: string;
  employee_profile_id: string;
  shift_date: string;
  start_time: string;
  end_time: string;
  role_label: string;
  status: string;
  notes: string | null;
  created_at: string;
}

export interface AttendanceRecordData {
  id: string;
  organization_id: string;
  branch_id: string;
  employee_profile_id: string;
  shift_id: string | null;
  clock_in_at: string;
  clock_out_at: string | null;
  break_minutes: number;
  status: string;
  notes: string | null;
  worked_minutes: number | null;
}

export interface WorkforceTaskData {
  id: string;
  organization_id: string;
  branch_id: string;
  assigned_employee_id: string | null;
  title: string;
  description: string | null;
  category: string;
  priority: string;
  due_at: string | null;
  status: string;
  completed_at: string | null;
  created_at: string;
}

export interface ShiftHandoverData {
  id: string;
  organization_id: string;
  branch_id: string;
  outgoing_employee_id: string | null;
  incoming_employee_id: string | null;
  handover_date: string;
  shift_label: string;
  summary: string;
  cash_drawer_note: string | null;
  stock_note: string | null;
  equipment_note: string | null;
  acknowledged_at: string | null;
  created_at: string;
}

export interface EquipmentAssetData {
  id: string;
  organization_id: string;
  branch_id: string;
  asset_code: string;
  name: string;
  equipment_type: string;
  brand: string | null;
  model: string | null;
  serial_number: string | null;
  purchase_date: string | null;
  warranty_expires_on: string | null;
  location_in_branch: string | null;
  maintenance_interval_days: number | null;
  last_maintenance_date: string | null;
  next_maintenance_due: string | null;
  service_provider_name: string | null;
  service_provider_phone: string | null;
  status: string;
  notes: string | null;
  is_maintenance_due: boolean;
  is_warranty_expiring: boolean;
  created_at: string;
}

export interface MaintenanceRecordData {
  id: string;
  organization_id: string;
  branch_id: string;
  equipment_id: string;
  record_type: string;
  severity: string;
  status: string;
  title: string;
  description: string | null;
  performed_by: string | null;
  cost_amount: string;
  currency: string;
  scheduled_for: string | null;
  completed_at: string | null;
  attachment_file_id: string | null;
  created_at: string;
}

export interface EquipmentRemindersData {
  overdue_count: number;
  due_soon_count: number;
  open_incidents_count: number;
  recurring_pattern_count: number;
  reminders: Array<{
    reminder_type:
      | "maintenance_overdue"
      | "maintenance_due_soon"
      | "warranty_expiring"
      | "recurring_incidents"
      | "open_incident";
    severity: "info" | "warning" | "critical";
    equipment_id: string;
    branch_id: string;
    asset_code: string;
    equipment_name: string;
    detail: string;
    due_date: string | null;
  }>;
}

export const fetchWorkforceShifts = (signal?: AbortSignal) =>
  apiRequest<WorkforceShiftData[]>("/workforce/shifts", { signal });

export const createWorkforceShift = (payload: {
  branch_id: string;
  employee_profile_id: string;
  shift_date: string;
  start_time: string;
  end_time: string;
  role_label: string;
  notes?: string;
}) =>
  apiRequest<WorkforceShiftData>("/workforce/shifts", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchAttendanceRecords = (signal?: AbortSignal) =>
  apiRequest<AttendanceRecordData[]>("/workforce/attendance", { signal });

export const clockInAttendance = (payload: {
  branch_id: string;
  employee_profile_id: string;
  notes?: string;
}) =>
  apiRequest<AttendanceRecordData>("/workforce/attendance/clock-in", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const clockOutAttendance = (
  attendanceId: string,
  payload: { break_minutes: number; notes?: string }
) =>
  apiRequest<AttendanceRecordData>(`/workforce/attendance/${attendanceId}/clock-out`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchWorkforceTasks = (signal?: AbortSignal) =>
  apiRequest<WorkforceTaskData[]>("/workforce/tasks", { signal });

export const createWorkforceTask = (payload: {
  branch_id: string;
  assigned_employee_id?: string | null;
  title: string;
  category: string;
  priority: string;
}) =>
  apiRequest<WorkforceTaskData>("/workforce/tasks", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateWorkforceTaskStatus = (
  taskId: string,
  status: "pending" | "in_progress" | "completed" | "cancelled"
) =>
  apiRequest<WorkforceTaskData>(`/workforce/tasks/${taskId}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });

export const fetchShiftHandovers = (signal?: AbortSignal) =>
  apiRequest<ShiftHandoverData[]>("/workforce/handovers", { signal });

export const createShiftHandover = (payload: {
  branch_id: string;
  handover_date: string;
  shift_label: "morning" | "afternoon" | "evening" | "closing";
  summary: string;
  cash_drawer_note?: string;
  stock_note?: string;
  equipment_note?: string;
}) =>
  apiRequest<ShiftHandoverData>("/workforce/handovers", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const acknowledgeShiftHandover = (handoverId: string) =>
  apiRequest<ShiftHandoverData>(`/workforce/handovers/${handoverId}/acknowledge`, {
    method: "POST",
  });

export const fetchEquipmentAssets = (signal?: AbortSignal) =>
  apiRequest<EquipmentAssetData[]>("/equipment", { signal });

export interface EquipmentAlertData {
  status: string;
  equipment_id: string;
  equipment_name: string;
  alert_message_fr: string;
  recommended_steps_fr: string[];
  telegram_url?: string | null;
  telegram_api_sent?: boolean;
  whatsapp_url: string | null;
  provider_name: string | null;
  provider_phone: string | null;
}

export const createEquipmentAsset = (payload: {
  branch_id: string;
  asset_code: string;
  name: string;
  equipment_type: string;
  brand?: string;
  model?: string;
  location_in_branch?: string;
  maintenance_interval_days?: number | null;
  next_maintenance_due?: string | null;
  warranty_expires_on?: string | null;
  service_provider_name?: string;
  service_provider_phone?: string;
  notes?: string;
}) =>
  apiRequest<EquipmentAssetData>("/equipment", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateEquipmentAsset = (
  equipmentId: string,
  payload: {
    name?: string;
    equipment_type?: string;
    brand?: string | null;
    model?: string | null;
    location_in_branch?: string | null;
    maintenance_interval_days?: number | null;
    next_maintenance_due?: string | null;
    warranty_expires_on?: string | null;
    service_provider_name?: string | null;
    service_provider_phone?: string | null;
    status?: "operational" | "maintenance_due" | "under_repair" | "retired";
    notes?: string | null;
  }
) =>
  apiRequest<EquipmentAssetData>(`/equipment/${equipmentId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const deleteEquipmentAsset = (equipmentId: string) =>
  apiRequest<DeleteResourceData>(`/equipment/${equipmentId}`, {
    method: "DELETE",
  });

export const dispatchEquipmentAlert = (equipmentId: string) =>
  apiRequest<EquipmentAlertData>(`/equipment/${equipmentId}/alert`, {
    method: "POST",
  });

export const fetchEquipmentReminders = (signal?: AbortSignal) =>
  apiRequest<EquipmentRemindersData>("/equipment/reminders", { signal });

export const fetchMaintenanceRecords = (equipmentId: string, signal?: AbortSignal) =>
  apiRequest<MaintenanceRecordData[]>(`/equipment/${equipmentId}/maintenance`, { signal });

export const createMaintenanceRecord = (
  equipmentId: string,
  payload: {
    record_type: "preventive" | "incident" | "repair" | "inspection" | "calibration";
    severity: "low" | "medium" | "high" | "critical";
    status: "open" | "scheduled" | "in_progress" | "resolved" | "closed";
    title: string;
    performed_by?: string;
    cost_amount: string;
  }
) =>
  apiRequest<MaintenanceRecordData>(`/equipment/${equipmentId}/maintenance`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateMaintenanceRecordStatus = (
  recordId: string,
  status: "open" | "scheduled" | "in_progress" | "resolved" | "closed"
) =>
  apiRequest<MaintenanceRecordData>(`/equipment/maintenance/${recordId}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });

export const getMaintenanceAttachmentUrl = (recordId: string) =>
  `${API_BASE}/equipment/maintenance/${recordId}/attachment`;

// ---------------------------------------------------------------------------
// Phase 7 — Deterministic Business Intelligence, Financials & Historical Reports
// ---------------------------------------------------------------------------

export interface ReportProvenanceData {
  period_start: string;
  period_end: string;
  period_preset: "today" | "7d" | "30d" | "custom";
  currency: string;
  data_source: string;
  generated_at: string;
  measurement_basis: "actual" | "actual_with_documented_estimates";
  assumptions: string[];
}

export interface DailySalesPointData {
  day: string;
  orders_count: number;
  revenue: string;
  average_basket: string;
}

export interface ProductPerformanceRowData {
  product_id: string | null;
  product_name: string;
  units_sold: number;
  revenue: string;
  order_share_percent: string;
}

export interface AnalyticsOverviewData {
  provenance: ReportProvenanceData;
  total_revenue: string;
  unpaid_revenue: string;
  orders_count: number;
  completed_orders_count: number;
  cancelled_orders_count: number;
  average_basket: string;
  qr_orders_count: number;
  pos_orders_count: number;
  orders_by_mode: Record<string, number>;
  daily_series: DailySalesPointData[];
  top_products: ProductPerformanceRowData[];
  underperforming_products: ProductPerformanceRowData[];
  inventory_sku_count: number;
  inventory_estimated_value: string;
  low_stock_count: number;
  expiring_soon_count: number;
  waste_events_count: number;
  waste_estimated_cost: string;
  pending_po_approvals_count: number;
  reservations_count: number;
  open_maintenance_incidents_count: number;
  overdue_equipment_count: number;
  pending_tasks_count: number;
}

export interface FinancialSummaryData {
  provenance: ReportProvenanceData;
  gross_sales_revenue: string;
  net_sales_ex_tax: string;
  tax_collected: string;
  paid_orders_revenue: string;
  unpaid_orders_revenue: string;
  approved_procurement_spend: string;
  supplier_invoices_total: string;
  supplier_invoices_paid: string;
  recorded_waste_cost: string;
  equipment_maintenance_cost: string;
  total_tracked_direct_costs: string;
  estimated_operating_margin_amount: string;
  estimated_operating_margin_percent: string | null;
}

export interface BranchComparisonData {
  provenance: ReportProvenanceData;
  branches: Array<{
    branch_id: string;
    branch_name: string;
    branch_code: string;
    orders_count: number;
    revenue: string;
    average_basket: string;
    low_stock_count: number;
    open_maintenance_incidents_count: number;
    active_employees_count: number;
    scheduled_shifts_count: number;
  }>;
}

export interface BusinessReportData {
  id: string;
  organization_id: string;
  branch_id: string | null;
  report_type: string;
  title: string;
  period_start: string;
  period_end: string;
  locale: string;
  currency: string;
  data_source: string;
  measurement_basis: string;
  assumptions: string[];
  payload: Record<string, unknown>;
  generated_at: string;
}

export const fetchAnalyticsOverview = (
  params: { period?: "today" | "7d" | "30d" | "custom"; start_date?: string; end_date?: string; branch_id?: string },
  signal?: AbortSignal
) => {
  const qs = new URLSearchParams();
  if (params.period) qs.set("period", params.period);
  if (params.start_date) qs.set("start_date", params.start_date);
  if (params.end_date) qs.set("end_date", params.end_date);
  if (params.branch_id) qs.set("branch_id", params.branch_id);
  return apiRequest<AnalyticsOverviewData>(`/analytics/overview?${qs.toString()}`, { signal });
};

export const fetchFinancialSummary = (
  params: { period?: "today" | "7d" | "30d" | "custom"; start_date?: string; end_date?: string; branch_id?: string },
  signal?: AbortSignal
) => {
  const qs = new URLSearchParams();
  if (params.period) qs.set("period", params.period);
  if (params.start_date) qs.set("start_date", params.start_date);
  if (params.end_date) qs.set("end_date", params.end_date);
  if (params.branch_id) qs.set("branch_id", params.branch_id);
  return apiRequest<FinancialSummaryData>(`/analytics/financial?${qs.toString()}`, { signal });
};

export const fetchBranchComparison = (
  params: { period?: "today" | "7d" | "30d" | "custom"; start_date?: string; end_date?: string },
  signal?: AbortSignal
) => {
  const qs = new URLSearchParams();
  if (params.period) qs.set("period", params.period);
  if (params.start_date) qs.set("start_date", params.start_date);
  if (params.end_date) qs.set("end_date", params.end_date);
  return apiRequest<BranchComparisonData>(`/analytics/branches?${qs.toString()}`, { signal });
};

export const fetchBusinessReports = (limit = 30, signal?: AbortSignal) =>
  apiRequest<BusinessReportData[]>(`/reports?limit=${limit}`, { signal });

export const generateBusinessReport = (payload: {
  report_type:
    | "daily"
    | "weekly"
    | "monthly"
    | "custom"
    | "branch_comparison"
    | "inventory_summary"
    | "financial_summary"
    | "operational_summary";
  title?: string;
  period_preset?: "today" | "7d" | "30d" | "custom";
  start_date?: string | null;
  end_date?: string | null;
  branch_id?: string | null;
  locale?: "fr" | "en" | "ar" | "ary";
}) =>
  apiRequest<BusinessReportData>("/reports", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const getReportCsvExportUrl = (reportId: string) =>
  `${API_BASE}/reports/${reportId}/export.csv`;

// ---------------------------------------------------------------------------
// Phase 8 — Provider-Independent AI Gateway, Owner Assistant & Agent Team
// ---------------------------------------------------------------------------

export interface AIAgentCatalogData {
  agent_name: string;
  required_permissions: string[];
  capabilities: string[];
  autonomous_mutations_allowed: boolean;
}

export interface AIToolExecutionData {
  id: string;
  agent_name: string;
  tool_name: string;
  required_permission: string;
  authorized: boolean;
  latency_ms: number;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  error_code: string | null;
  created_at: string;
}

export interface AIMessageData {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  agent_name: string | null;
  content: string;
  response_locale: string;
  provider_used: string | null;
  model_used: string | null;
  prompt_version: string | null;
  provenance: Record<string, unknown>;
  suggested_actions: Array<{
    action_type: string;
    title: string;
    detail: string;
    target_route: string;
    approval_required: boolean;
  }>;
  security_flags: string[];
  created_at: string;
}

export interface AIConversationSummaryData {
  id: string;
  branch_id: string | null;
  title: string;
  response_locale: string;
  created_at: string;
  updated_at: string;
}

export interface AIConversationDetailData {
  conversation: AIConversationSummaryData;
  messages: AIMessageData[];
}

export interface AIAssistantAskResponseData {
  conversation_id: string;
  routed_agent: string;
  reply: AIMessageData;
  tool_executions: AIToolExecutionData[];
}

export interface AIUsageSummaryData {
  organization_id: string;
  monthly_request_count: number;
  monthly_request_quota: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_estimated_cost_usd: string;
  active_provider: string;
  fallback_provider: string;
  recent_tool_executions: AIToolExecutionData[];
}

export const fetchAIAgents = (signal?: AbortSignal) =>
  apiRequest<AIAgentCatalogData[]>("/ai/agents", { signal });

export const fetchAIConversations = (signal?: AbortSignal) =>
  apiRequest<AIConversationSummaryData[]>("/ai/conversations", { signal });

export const fetchAIConversationDetail = (conversationId: string, signal?: AbortSignal) =>
  apiRequest<AIConversationDetailData>(`/ai/conversations/${conversationId}`, { signal });

export const fetchAIUsageSummary = (signal?: AbortSignal) =>
  apiRequest<AIUsageSummaryData>("/ai/usage", { signal });

interface AIAssistantAskPayload {
  message: string;
  conversation_id?: string | null;
  branch_id?: string | null;
  preferred_agent?: string | null;
  response_locale?: "fr" | "en" | "ar" | "ary";
  period_preset?: "today" | "7d" | "30d";
  page_context?: "dashboard" | "analytics" | "inventory" | "operations" | "workforce" |
    "employees" | "equipment" | "customers" | "automations" | "billing" | "profile" |
    "vision" | "supplier-portal" | "assistant" | "onboarding";
}

export const askAIAssistant = (payload: AIAssistantAskPayload) =>
  apiRequest<AIAssistantAskResponseData>("/ai/assistant/ask", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export async function streamAIAssistant(
  payload: AIAssistantAskPayload,
  onDelta: (text: string) => void,
  signal?: AbortSignal
): Promise<AIAssistantAskResponseData> {
  const response = await fetchApiResponse(
    "/ai/assistant/ask/stream",
    { method: "POST", body: JSON.stringify(payload), signal },
    "text/event-stream"
  );
  if (!response.body || !response.headers.get("Content-Type")?.startsWith("text/event-stream")) {
    throw new Error("Expected an assistant event stream.");
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) throw new Error("Assistant stream ended before completion.");
      buffer += value;

      let boundary = /\r?\n\r?\n/.exec(buffer);
      while (boundary) {
        const event = buffer.slice(0, boundary.index);
        buffer = buffer.slice(boundary.index + boundary[0].length);
        const [eventLine, dataLine] = event.split(/\r?\n/, 2);
        if (dataLine?.startsWith("data: ")) {
          const data = dataLine.slice("data: ".length);
          if (eventLine === "event: complete") {
            return JSON.parse(data) as AIAssistantAskResponseData;
          }
          if (eventLine === "event: error") {
            const problem = JSON.parse(data) as ApiProblemError;
            throw new ApiClientError(problem.status ?? 500, problem);
          }
          if (eventLine === "event: delta") {
            onDelta((JSON.parse(data) as { text: string }).text);
          }
        }
        boundary = /\r?\n\r?\n/.exec(buffer);
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

// ---------------------------------------------------------------------------
// Phase 9 — Controlled Idempotent Automations & Multi-Channel Notifications
// ---------------------------------------------------------------------------

export interface WorkflowData {
  id: string;
  organization_id: string;
  branch_id: string | null;
  name: string;
  description: string | null;
  trigger_type: string;
  conditions: Record<string, unknown>;
  action_type: string;
  action_config: Record<string, unknown>;
  requires_approval: boolean;
  max_retries: number;
  status: string;
  last_triggered_at: string | null;
  created_at: string;
}

export interface WorkflowExecutionData {
  id: string;
  workflow_id: string;
  idempotency_key: string;
  mode: string;
  status: string;
  conditions_matched: boolean;
  action_result: Record<string, unknown>;
  attempt_count: number;
  error_message: string | null;
  approved_at: string | null;
  completed_at: string | null;
  created_at: string;
  deduplicated: boolean;
  retry_block_reason?: "outside_branch" | "not_failed" | "workflow_inactive" | "unsafe_action" | null;
}

export interface NotificationPreferenceData {
  id: string;
  language: "fr" | "en" | "ar" | "ary";
  channels: Record<string, boolean>;
  frequency: "realtime" | "hourly_digest" | "daily_digest";
  min_severity: "info" | "warning" | "critical";
  quiet_hours_start: string | null;
  quiet_hours_end: string | null;
  categories: string[];
  opted_out: boolean;
  whatsapp_opted_in: boolean;
}

export interface NotificationData {
  id: string;
  category: string;
  severity: string;
  channel: string;
  delivery_status: string;
  title: string;
  body: string;
  locale: string;
  is_confidential: boolean;
  resource_route: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export const fetchWorkflows = (signal?: AbortSignal) =>
  apiRequest<WorkflowData[]>("/automations/workflows", { signal });

export const createWorkflow = (payload: {
  branch_id?: string | null;
  name: string;
  description?: string;
  trigger_type: string;
  conditions?: Record<string, unknown>;
  action_type: string;
  action_config?: Record<string, unknown>;
  requires_approval?: boolean;
}) =>
  apiRequest<WorkflowData>("/automations/workflows", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateWorkflowStatus = (
  workflowId: string,
  status: "active" | "paused" | "disabled"
) =>
  apiRequest<WorkflowData>(`/automations/workflows/${workflowId}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });

export const triggerWorkflow = (
  workflowId: string,
  payload: {
    idempotency_key: string;
    mode: "live" | "dry_run";
    trigger_payload?: Record<string, unknown>;
  }
) =>
  apiRequest<WorkflowExecutionData>(`/automations/workflows/${workflowId}/trigger`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchWorkflowExecutions = (signal?: AbortSignal) =>
  apiRequest<WorkflowExecutionData[]>("/automations/executions", { signal });

export const retryWorkflowExecution = (executionId: string, expectedAttemptCount: number) =>
  apiRequest<WorkflowExecutionData>(`/automations/executions/${executionId}/retry`, {
    method: "POST",
    body: JSON.stringify({ expected_attempt_count: expectedAttemptCount }),
  });

export const decideWorkflowExecution = (
  executionId: string,
  decision: "approve" | "reject"
) =>
  apiRequest<WorkflowExecutionData>(`/automations/executions/${executionId}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision }),
  });

export const fetchNotificationPreferences = (signal?: AbortSignal) =>
  apiRequest<NotificationPreferenceData>("/notifications/preferences", { signal });

export const updateNotificationPreferences = (
  payload: Partial<{
    language: "fr" | "en" | "ar" | "ary";
    channels: Record<string, boolean>;
    frequency: "realtime" | "hourly_digest" | "daily_digest";
    min_severity: "info" | "warning" | "critical";
    quiet_hours_start: string | null;
    quiet_hours_end: string | null;
    opted_out: boolean;
    whatsapp_opt_in: boolean;
  }>
) =>
  apiRequest<NotificationPreferenceData>("/notifications/preferences", {
    method: "PUT",
    body: JSON.stringify(payload),
  });

export const fetchNotifications = (signal?: AbortSignal) =>
  apiRequest<NotificationData[]>("/notifications", { signal });

export const markNotificationRead = (notificationId: string) =>
  apiRequest<NotificationData>(`/notifications/${notificationId}/read`, {
    method: "POST",
  });

// ---------------------------------------------------------------------------
// Phase 10 — Customer Intelligence, Loyalty & Approval-Gated Marketing
// ---------------------------------------------------------------------------

export interface CustomerData {
  id: string;
  full_name: string;
  email: string | null;
  phone_number: string | null;
  preferred_locale: string;
  marketing_opt_in: boolean;
  loyalty_points: number;
  loyalty_tier: string;
  visits_count: number;
  total_spent: string;
  notes: string | null;
  created_at: string;
}

export interface CustomerFeedbackData {
  id: string;
  order_number: string | null;
  customer_name: string | null;
  rating: number;
  comment: string | null;
  category: string;
  sentiment: string;
  status: string;
  staff_response: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface FeedbackSummaryData {
  total_reviews: number;
  average_rating: string | null;
  positive_count: number;
  neutral_count: number;
  negative_count: number;
  open_complaints_count: number;
  by_category: Record<string, number>;
}

export interface MarketingCampaignData {
  id: string;
  name: string;
  campaign_type: string;
  target_segment: string;
  locale: string;
  headline: string;
  message_body: string;
  promo_code: string | null;
  discount_percent: string | null;
  status: string;
  consented_audience_count: number;
  starts_at?: string | null;
  ends_at?: string | null;
  conditions_note?: string | null;
  approved_at: string | null;
  launched_at: string | null;
  created_at: string;
}

export const fetchCustomers = (signal?: AbortSignal) =>
  apiRequest<CustomerData[]>("/customers", { signal });

export const fetchRfmInsights = (signal?: AbortSignal) =>
  apiRequest<RfmInsightsData>("/customers/rfm-segments", { signal });

export const draftFeedbackReply = (
  feedbackId: string,
  locale: "fr" | "en" | "ar" | "ary"
) =>
  apiRequest<{
    feedback_id: string;
    locale: string;
    draft_reply: string;
    requires_human_review: boolean;
  }>(`/feedback/${feedbackId}/draft-reply`, {
    method: "POST",
    body: JSON.stringify({ locale }),
  });

export const createCustomer = (payload: {
  full_name: string;
  email?: string;
  phone_number?: string;
  preferred_locale?: "fr" | "en" | "ar" | "ary";
  marketing_opt_in?: boolean;
}) =>
  apiRequest<CustomerData>("/customers", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const deleteCustomer = (customerId: string) =>
  apiRequest<DeleteResourceData>(`/customers/${customerId}`, {
    method: "DELETE",
  });

export const adjustCustomerLoyalty = (
  customerId: string,
  payload: {
    transaction_type: "earn" | "redeem" | "adjustment";
    points: number;
    reason: string;
    spent_amount?: string;
  }
) =>
  apiRequest<{ id: string; balance_after: number }>(`/customers/${customerId}/loyalty`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchFeedbackList = (signal?: AbortSignal) =>
  apiRequest<CustomerFeedbackData[]>("/feedback", { signal });

export const fetchFeedbackSummary = (signal?: AbortSignal) =>
  apiRequest<FeedbackSummaryData>("/feedback/summary", { signal });

export const resolveFeedbackItem = (
  feedbackId: string,
  payload: { status: "open" | "in_review" | "resolved"; staff_response?: string }
) =>
  apiRequest<CustomerFeedbackData>(`/feedback/${feedbackId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const submitPublicFeedback = (
  slug: string,
  payload: { rating: number; comment?: string; customer_name?: string; order_number?: string }
) =>
  apiRequest<{ id: string; sentiment: string; category: string; message: string }>(
    `/public/feedback/${encodeURIComponent(slug)}`,
    { method: "POST", body: JSON.stringify(payload) }
  );

export const fetchMarketingCampaigns = (signal?: AbortSignal) =>
  apiRequest<MarketingCampaignData[]>("/marketing/campaigns", { signal });

export const draftCampaignCopy = (payload: {
  campaign_type?: string;
  locale: "fr" | "en" | "ar" | "ary";
  product_name?: string;
  discount_percent?: string;
}) =>
  apiRequest<{
    locale: string;
    headline: string;
    message_body: string;
    suggested_promo_code: string;
  }>("/marketing/campaigns/draft-copy", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const createMarketingCampaign = (payload: {
  name: string;
  campaign_type: string;
  target_segment: string;
  locale: "fr" | "en" | "ar" | "ary";
  headline: string;
  message_body: string;
  promo_code?: string;
  discount_percent?: string;
  starts_at?: string | null;
  ends_at?: string | null;
  conditions_note?: string | null;
  auto_activate?: boolean;
}) =>
  apiRequest<MarketingCampaignData>("/marketing/campaigns", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateMarketingCampaign = (
  campaignId: string,
  payload: {
    name?: string;
    campaign_type?: string;
    target_segment?: string;
    locale?: "fr" | "en" | "ar" | "ary";
    headline?: string;
    message_body?: string;
    promo_code?: string | null;
    discount_percent?: string | null;
    status?: "draft" | "pending_approval" | "active" | "paused" | "rejected";
    starts_at?: string | null;
    ends_at?: string | null;
    conditions_note?: string | null;
  }
) =>
  apiRequest<MarketingCampaignData>(`/marketing/campaigns/${campaignId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const deleteMarketingCampaign = (campaignId: string) =>
  apiRequest<DeleteResourceData>(`/marketing/campaigns/${campaignId}`, {
    method: "DELETE",
  });

export const decideMarketingCampaign = (
  campaignId: string,
  decision: "approve_and_activate" | "reject"
) =>
  apiRequest<MarketingCampaignData>(`/marketing/campaigns/${campaignId}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision }),
  });

// ---------------------------------------------------------------------------
// Phase 11 — Optional Edge-First Smart Vision (CNDP & Human Review Gated)
// ---------------------------------------------------------------------------

export interface VisionOverviewData {
  camera_required: boolean;
  module_enabled: boolean;
  total_cameras: number;
  active_cameras: number;
  cndp_acknowledged_cameras: number;
  people_in_24h: number;
  people_out_24h: number;
  latest_occupancy_count: number | null;
  latest_occupancy_capacity: number | null;
  avg_counter_wait_seconds_24h: number | null;
  pending_human_reviews: number;
  facial_recognition_allowed: boolean;
  recommended_stack: Record<string, string>;
  privacy_notice: string;
  validation_notice: string;
}

export interface CameraDeviceData {
  id: string;
  organization_id: string;
  branch_id: string;
  name: string;
  location_label: string;
  camera_role: string;
  rtsp_host_masked: string | null;
  ingest_token_prefix: string | null;
  zones: Array<Record<string, unknown>>;
  enabled_modules: string[];
  privacy_mask_zones: Array<Record<string, unknown>>;
  retention_days: number;
  facial_recognition_disabled: boolean;
  cndp_review_acknowledged: boolean;
  cndp_acknowledged_at: string | null;
  cndp_declaration_reference: string | null;
  public_signage_confirmed: boolean;
  status: string;
  edge_software_version: string | null;
  last_heartbeat_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CameraWithIngestTokenData {
  camera: CameraDeviceData;
  edge_ingest_token: string;
  security_notice: string;
}

export interface VisionEventData {
  id: string;
  organization_id: string;
  branch_id: string;
  camera_id: string;
  event_type: string;
  captured_at: string;
  zone_id: string | null;
  zone_name: string | null;
  people_in: number | null;
  people_out: number | null;
  occupancy_count: number | null;
  occupancy_capacity: number | null;
  counter_stage: string | null;
  queue_length: number | null;
  avg_wait_seconds: number | null;
  observed_till_interactions: number | null;
  pos_orders_matched: number | null;
  discrepancy_delta: number | null;
  confidence: string | null;
  model_name: string | null;
  edge_node_id: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface VisionAlertReviewData {
  id: string;
  organization_id: string;
  branch_id: string;
  camera_id: string;
  vision_event_id: string;
  alert_type: string;
  severity: string;
  summary: string;
  status: string;
  reviewer_notes: string | null;
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export const fetchVisionOverview = (
  branchId?: string,
  signal?: AbortSignal,
  since?: string
) => {
  const qs = new URLSearchParams();
  if (branchId) qs.set("branch_id", branchId);
  if (since) qs.set("since", since);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<VisionOverviewData>(`/vision/overview${suffix}`, { signal });
};

export const fetchVisionCameras = (signal?: AbortSignal) =>
  apiRequest<CameraDeviceData[]>("/vision/cameras", { signal });

export const registerVisionCamera = (payload: {
  branch_id: string;
  name: string;
  location_label: string;
  camera_role: "entrance" | "seating" | "counter" | "till_area" | "multi_purpose";
  rtsp_url?: string;
  zones?: Array<{
    zone_id: string;
    name: string;
    zone_type:
      | "entrance_line"
      | "seating_area"
      | "counter_prep"
      | "counter_ready"
      | "counter_pickup"
      | "till_zone";
    polygon: number[][];
    capacity?: number;
  }>;
  privacy_mask_zones?: Array<{
    mask_id: string;
    reason: string;
    polygon: number[][];
  }>;
  enabled_modules: Array<
    "people_counting" | "occupancy_intelligence" | "counter_eye" | "smart_till_check"
  >;
  retention_days: number;
  cndp_signage_confirmed?: boolean;
  cndp_declaration_reference?: string;
}) =>
  apiRequest<CameraWithIngestTokenData>("/vision/cameras", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const acknowledgeCameraCndp = (
  cameraId: string,
  payload: {
    cndp_review_acknowledged: boolean;
    public_signage_confirmed: boolean;
    cndp_declaration_reference?: string;
  }
) =>
  apiRequest<CameraDeviceData>(`/vision/cameras/${cameraId}/cndp-acknowledge`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const updateVisionCamera = (
  cameraId: string,
  payload: {
    status?: "configured" | "active" | "paused" | "offline" | "disabled";
    retention_days?: number;
  }
) =>
  apiRequest<CameraDeviceData>(`/vision/cameras/${cameraId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const rotateCameraEdgeToken = (cameraId: string) =>
  apiRequest<CameraWithIngestTokenData>(`/vision/cameras/${cameraId}/rotate-token`, {
    method: "POST",
  });

export const deleteVisionCamera = (cameraId: string) =>
  apiRequest<{ status: string; camera_id: string }>(`/vision/cameras/${cameraId}`, {
    method: "DELETE",
  });

export const fetchVisionEvents = (
  params?: { event_type?: string; limit?: number; since?: string },
  signal?: AbortSignal
) => {
  const qs = new URLSearchParams();
  if (params?.event_type) qs.set("event_type", params.event_type);
  if (params?.limit) qs.set("limit", String(params.limit));
  if (params?.since) qs.set("since", params.since);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<VisionEventData[]>(`/vision/events${suffix}`, { signal });
};

export const fetchVisionReviews = (signal?: AbortSignal) =>
  apiRequest<VisionAlertReviewData[]>("/vision/reviews", { signal });

export interface BrowserVisionIngestPayload {
  event_type: "people_count" | "occupancy_snapshot" | "counter_eye" | "smart_till_check";
  zone_id?: string;
  zone_name?: string;
  people_in?: number;
  people_out?: number;
  occupancy_count?: number;
  occupancy_capacity?: number;
  counter_stage?: "preparation" | "ready" | "pickup";
  queue_length?: number;
  avg_wait_seconds?: number;
  observed_till_interactions?: number;
  window_minutes?: number;
  confidence?: number;
  model_name?: string;
  edge_node_id?: string;
  metadata_json?: Record<string, unknown>;
}

export const ingestBrowserVisionEvent = (
  cameraId: string,
  payload: BrowserVisionIngestPayload
) =>
  apiRequest<{ event_id: string; captured_at: string; review_alert_created: boolean }>(
    `/vision/cameras/${cameraId}/live-ingest`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );

// Solution 1 — Phone QR Web Camera & WebRTC P2P Signaling (zero cloud video)
export interface EdgeCameraConfigData {
  camera_id: string;
  name: string;
  location_label: string;
  status: string;
  enabled_modules: string[];
  zones: Array<Record<string, unknown>>;
  privacy_mask_zones: Array<Record<string, unknown>>;
  cndp_ready: boolean;
}

export interface WebRTCSignalData {
  id: string;
  camera_id: string;
  session_code: string;
  viewer_offer_sdp: string | null;
  camera_answer_sdp: string | null;
  viewer_ice_candidates: Array<Record<string, unknown>>;
  camera_ice_candidates: Array<Record<string, unknown>>;
  status: string;
  expires_at: string;
}

export const createCameraWebRTCOffer = (
  cameraId: string,
  payload: { offer_sdp: string; ice_candidates?: Array<Record<string, unknown>> }
) =>
  apiRequest<WebRTCSignalData>(`/vision/cameras/${cameraId}/webrtc/offer`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchCameraWebRTCSignal = (
  cameraId: string,
  sessionCode: string,
  signal?: AbortSignal
) =>
  apiRequest<WebRTCSignalData>(
    `/vision/cameras/${cameraId}/webrtc/${encodeURIComponent(sessionCode)}`,
    { signal }
  );

async function edgeTokenRequest<T>(
  path: string,
  edgeToken: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Vision-Edge-Token", edgeToken);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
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

export const fetchPhoneCameraConfig = (edgeToken: string) =>
  edgeTokenRequest<EdgeCameraConfigData>("/vision/edge/config", edgeToken);

export const sendPhoneCameraHeartbeat = (
  edgeToken: string,
  payload: {
    edge_node_id: string;
    edge_software_version: string;
    frames_processed: number;
    pending_offline_events: number;
    zero_disk_retention_verified: boolean;
  }
) =>
  edgeTokenRequest<{ status: string; camera_status: string; server_time: string }>(
    "/vision/edge/heartbeat",
    edgeToken,
    { method: "POST", body: JSON.stringify(payload) }
  );

export const sendPhoneCameraEvent = (
  edgeToken: string,
  payload: BrowserVisionIngestPayload
) =>
  edgeTokenRequest<{ event_id: string; captured_at: string; review_alert_created: boolean }>(
    "/vision/edge/ingest",
    edgeToken,
    { method: "POST", body: JSON.stringify(payload) }
  );

export const pollPhonePendingWebRTC = (edgeToken: string) =>
  edgeTokenRequest<WebRTCSignalData | null>("/vision/edge/webrtc/pending", edgeToken);

export const submitPhoneWebRTCAnswer = (
  edgeToken: string,
  sessionCode: string,
  payload: { answer_sdp: string; ice_candidates?: Array<Record<string, unknown>> }
) =>
  edgeTokenRequest<WebRTCSignalData>(
    `/vision/edge/webrtc/${encodeURIComponent(sessionCode)}/answer`,
    edgeToken,
    { method: "POST", body: JSON.stringify(payload) }
  );

// Solution 2 — Zero-Docker CAFFÉA Bridge (6-Digit Pairing + ONVIF Auto-Discovery)
export interface DiscoveredOnvifCameraData {
  ip: string;
  port: number;
  brand: string;
  model: string | null;
  hardware_id: string | null;
  suggested_rtsp_path: string;
}

export interface BridgePairingData {
  id: string;
  organization_id: string;
  branch_id: string;
  pairing_code: string;
  bridge_name: string;
  bridge_token_prefix: string | null;
  status: string;
  discovered_cameras: DiscoveredOnvifCameraData[];
  software_version: string | null;
  last_seen_at: string | null;
  expires_at: string;
  created_at: string;
}

export const createVisionBridgePairing = (payload: {
  branch_id: string;
  bridge_name?: string;
}) =>
  apiRequest<BridgePairingData>("/vision/bridges/pairing", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchVisionBridges = (signal?: AbortSignal) =>
  apiRequest<BridgePairingData[]>("/vision/bridges", { signal });

export const revokeVisionBridge = (bridgeId: string) =>
  apiRequest<{ status: string; bridge_id: string }>(`/vision/bridges/${bridgeId}`, {
    method: "DELETE",
  });

export interface LiveTableStatusData {
  table_id: string;
  table_number: string;
  zone: string;
  capacity: number;
  status: string;
  qr_linked: boolean;
  qr_label: string | null;
  qr_public_code: string | null;
  qr_menu_path: string | null;
  active_order_number: string | null;
  active_order_status: string | null;
  active_order_source: string | null;
  order_wait_minutes: number | null;
  estimated_ready_minutes: number | null;
  delivery_delayed: boolean;
  dual_verified_status: string;
  assigned_server_name: string | null;
  assigned_server_phone: string | null;
  replacement_server_name: string | null;
  next_reservation_name: string | null;
  next_reservation_at: string | null;
  next_reservation_party_size: number | null;
}

export interface LiveCounterOrderData {
  order_id: string;
  order_number: string;
  table_number: string | null;
  zone: string | null;
  assigned_server_name: string | null;
  assigned_server_phone: string | null;
  source: string;
  status: string;
  customer_name: string | null;
  total_amount: string;
  currency: string;
  wait_minutes: number;
  estimated_ready_minutes: number;
  is_delayed: boolean;
}

export interface LiveStockConsumptionData {
  item_id: string;
  sku: string;
  name: string;
  category: string;
  unit: string;
  storage_location: string | null;
  current_quantity: number;
  min_stock_level: number;
  estimated_packs_remaining: number;
  estimated_consumed_today: number;
  projected_hours_left: number | null;
  stock_status: "ok" | "low_stock" | "critical_stock";
}

export interface LiveStaffPunctualityData {
  shift_id: string;
  employee_name: string;
  employee_phone: string | null;
  role_label: string;
  assigned_zone: string | null;
  scheduled_start: string;
  scheduled_end: string;
  clock_in_at: string | null;
  punctuality_status: "on_time" | "late" | "not_clocked_in" | "upcoming";
  late_minutes: number;
}

export interface LiveOperationalAlertData {
  category: "table_delay" | "counter_pos" | "reservation" | "staff" | "occupancy" | "stock_low";
  severity: "info" | "warning" | "high";
  title: string;
  detail: string;
  target_server_name: string | null;
  target_server_phone: string | null;
}

export interface VisionAiCalibrationStatusData {
  camera_detections_today: number;
  pos_orders_today: number;
  camera_vs_pos_accuracy_pct: number;
  drift_pct: number;
  calibration_factor: number;
  calibration_status: "calibrated" | "drift_detected" | "learning_needed";
  last_reconciled_at: string | null;
  recommendation_fr: string;
}

export interface LiveCameraFusionData {
  last_detection_at: string | null;
  cameras_online_now: number;
  clients_in_room_now: number;
  clients_at_counter_now: number;
  staff_at_counter_now: number;
  drinks_on_counter_now: number;
  drinks_in_room_now: number;
  tables_occupied_vision_now: number;
  tables_waiting_service_now: number;
  tables_needing_cleanup_now: number;
  stock_containers_visible_now: number;
  vision_drinks_estimated_today: number;
}

export interface VisionLiveOperationsData {
  generated_at: string;
  organization_slug: string;
  cafe_is_open?: boolean;
  cafe_hours_label?: string;
  cafe_status_label?: string;
  tables_total: number;
  tables_available: number;
  tables_occupied: number;
  tables_reserved: number;
  tables_with_qr: number;
  delayed_orders_count: number;
  active_counter_orders_count: number;
  staff_on_time_count: number;
  staff_late_count: number;
  low_stock_count: number;
  orders_served_today: number;
  ai_calibration: VisionAiCalibrationStatusData;
  live_camera_fusion: LiveCameraFusionData;
  tables_live: LiveTableStatusData[];
  counter_orders_live: LiveCounterOrderData[];
  stock_consumption_live: LiveStockConsumptionData[];
  staff_punctuality_live: LiveStaffPunctualityData[];
  operational_alerts: LiveOperationalAlertData[];
}

export interface CameraAiCalibrateData {
  camera_id: string;
  detected_role: "entrance" | "seating" | "counter" | "till_area" | "multi_purpose";
  scene_summary_fr: string;
  estimated_seat_capacity: number;
  recommended_modules: Array<
    "people_counting" | "occupancy_intelligence" | "counter_eye" | "smart_till_check"
  >;
  provider_used: string;
  applied: boolean;
}

export interface DelayAlertDispatchData {
  status: "dispatched";
  alert_message_fr: string;
  telegram_url?: string | null;
  telegram_api_sent?: boolean;
  resolved_server_telegram?: string | null;
  whatsapp_url: string | null;
  resolved_server_name?: string | null;
  resolved_server_phone?: string | null;
  whatsapp_api_sent?: boolean;
  cafe_is_open?: boolean;
}

export type VisionHdEntityKind =
  | "client_room"
  | "client_counter"
  | "staff_counter"
  | "drink_counter"
  | "drink_room"
  | "table_occupied"
  | "table_waiting"
  | "table_cleanup"
  | "table_free"
  | "stock_item";

export interface VisionHdDetectionBoxData {
  box_2d: [number, number, number, number];
  kind: VisionHdEntityKind;
  label_fr: string;
  confidence: number;
}

export interface VisionHdStockObservationData {
  item_label: string;
  estimated_qty: number;
  level: "ok" | "low" | "critical";
}

export interface VisionHdSceneSummaryData {
  persons_total: number;
  clients_in_room: number;
  clients_at_counter: number;
  staff_at_counter: number;
  drinks_on_counter: number;
  drinks_in_room: number;
  tables_occupied_vision: number;
  tables_free_vision: number;
  tables_waiting_service: number;
  tables_needing_cleanup: number;
  stock_containers_visible: number;
}

export interface VisionHdFrameAnalyzePayload {
  masked_frame_jpeg_b64: string;
  auto_ingest?: boolean;
  deep_scan?: boolean;
  previous_occupancy?: number | null;
  previous_drinks_on_counter?: number | null;
}

export interface VisionHdFrameAnalyzeData {
  camera_id: string;
  provider_used: string;
  model_used: string;
  latency_ms: number;
  ingested_events: number;
  operational_summary_fr: string;
  scene: VisionHdSceneSummaryData;
  detections: VisionHdDetectionBoxData[];
  stock_observations: VisionHdStockObservationData[];
}

export const analyzeCameraFrameHd = (
  cameraId: string,
  payload: VisionHdFrameAnalyzePayload
) =>
  apiRequest<VisionHdFrameAnalyzeData>(`/vision/cameras/${cameraId}/analyze-frame`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const analyzePhoneCameraFrameHd = (
  edgeToken: string,
  payload: VisionHdFrameAnalyzePayload
) =>
  edgeTokenRequest<VisionHdFrameAnalyzeData>("/vision/edge/analyze-frame", edgeToken, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchVisionLiveOperations = (branchId?: string, signal?: AbortSignal) => {
  const qs = branchId ? `?branch_id=${encodeURIComponent(branchId)}` : "";
  return apiRequest<VisionLiveOperationsData>(`/vision/live-operations${qs}`, { signal });
};

export const calibrateCameraWithAi = (
  cameraId: string,
  payload: { masked_frame_jpeg_b64?: string | null; apply_changes?: boolean }
) =>
  apiRequest<CameraAiCalibrateData>(`/vision/cameras/${cameraId}/ai-calibrate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export interface CameraAiFloorplanTableData {
  table_number: string;
  zone: string;
  capacity: number;
  pos_x: number;
  pos_y: number;
  detected_status: "available" | "occupied" | "needs_cleaning";
}

export interface CameraAiFloorplanData {
  camera_id: string;
  provider_used: string;
  model_used: string;
  layout_summary_fr: string;
  counter_detected: boolean;
  counter_zone_polygon: number[][];
  seating_zone_polygon: number[][];
  till_zone_polygon: number[][];
  detected_tables: CameraAiFloorplanTableData[];
  tables_created: number;
  tables_updated: number;
  qr_codes_created: number;
  applied: boolean;
}

export const generateAiCafeFloorplan = (
  cameraId: string,
  payload: {
    masked_frame_jpeg_b64: string;
    apply_to_cafe?: boolean;
    auto_create_qr?: boolean;
  }
) =>
  apiRequest<CameraAiFloorplanData>(`/vision/cameras/${cameraId}/ai-floorplan`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const dispatchVisionDelayAlert = (payload: {
  table_number?: string | null;
  order_number?: string | null;
  wait_minutes?: number;
  server_name?: string | null;
  server_phone?: string | null;
  server_telegram_username?: string | null;
  server_telegram_chat_id?: string | null;
  custom_note?: string | null;
}) =>
  apiRequest<DelayAlertDispatchData>("/vision/alerts/notify-delay", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const reconcileVisionAiCalibration = (branchId?: string) => {
  const qs = branchId ? `?branch_id=${encodeURIComponent(branchId)}` : "";
  return apiRequest<VisionAiCalibrationStatusData>(`/vision/ai-calibration/reconcile${qs}`, {
    method: "POST",
  });
};

// Universal POS Connector API
export type PosProviderKey =
  | "loyverse"
  | "square"
  | "sumup"
  | "lightspeed"
  | "zelty"
  | "odoo_pos"
  | "caisse_maroc"
  | "generic_webhook";

export interface PosConnectorStatusData {
  connected: boolean;
  provider: PosProviderKey;
  branch_id: string | null;
  organization_slug: string;
  webhook_url: string;
  webhook_secret_prefix: string | null;
  webhook_secret_once: string | null;
  auto_deduct_stock: boolean;
  last_sync_at: string | null;
  synced_orders_count: number;
}

export interface PosTicketIngestData {
  order_id: string;
  order_number: string;
  status: string;
  items_count: number;
  stock_items_updated: number;
  total_amount: string;
  currency: string;
}

export interface PosCsvImportData {
  orders_imported: number;
  orders_already_imported: number;
  items_imported: number;
  stock_items_updated: number;
  skipped_rows: number;
}

export const fetchPosConnectorStatus = (signal?: AbortSignal) =>
  apiRequest<PosConnectorStatusData>("/operations/pos-connector", { signal });

export const configurePosConnector = (payload: {
  provider: PosProviderKey;
  branch_id: string;
  auto_deduct_stock?: boolean;
  rotate_secret?: boolean;
}) =>
  apiRequest<PosConnectorStatusData>("/operations/pos-connector/configure", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const sendTestPosTicket = (payload: {
  external_order_id?: string | null;
  table_number?: string | null;
  customer_name?: string | null;
  status?: "pending" | "preparing" | "ready" | "served" | "completed";
  currency?: string;
  items: Array<{ name: string; quantity: number; unit_price: string }>;
}) =>
  apiRequest<PosTicketIngestData>("/operations/pos-connector/test-ticket", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const importPosOrdersCsv = (file: File) => {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<PosCsvImportData>("/operations/pos-connector/import-csv", {
    method: "POST",
    body: form,
  });
};

export const decideVisionReview = (
  reviewId: string,
  payload: {
    status: "verified_benign" | "pos_sync_gap" | "escalated_audit" | "dismissed";
    reviewer_notes: string;
  }
) =>
  apiRequest<VisionAlertReviewData>(`/vision/reviews/${reviewId}/decision`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

// ---------------------------------------------------------------------------
// Phase 12 — Commercial Subscriptions, Backend Entitlements & Billing Ledger
// ---------------------------------------------------------------------------

export type PlanCode =
  | "trial"
  | "basic"
  | "professional"
  | "advanced_ai"
  | "multi_branch"
  | "enterprise";

export type PaymentProviderCode =
  | "manual_invoice"
  | "cmi_morocco"
  | "payzone_morocco"
  | "stripe";

export interface EntitlementLimitsData {
  max_branches: number;
  max_employees: number;
  monthly_ai_requests: number;
  max_camera_channels: number;
  storage_mb: number;
  report_history_days: number;
  monthly_messages_quota: number;
  smart_vision_enabled: boolean;
  supplier_portal_enabled: boolean;
  automations_enabled: boolean;
}

export interface PlanCatalogEntryData {
  plan_code: PlanCode;
  name: string;
  description: string;
  pricing_status: "validated" | "on_request";
  monthly_price_mad: string | null;
  entitlements: EntitlementLimitsData;
}

export interface PaymentProviderStatusData {
  provider: PaymentProviderCode;
  display_name: string;
  region: string;
  currencies: string[];
  configured: boolean;
  tokenized_only: boolean;
  notes: string;
}

export interface PlanCatalogResponseData {
  plans: PlanCatalogEntryData[];
  providers: PaymentProviderStatusData[];
  pricing_notice: string;
}

export interface SubscriptionData {
  id: string;
  organization_id: string;
  plan_code: PlanCode;
  status: string;
  billing_cycle: "monthly" | "annual";
  payment_provider: PaymentProviderCode;
  external_customer_ref: string | null;
  external_subscription_ref: string | null;
  currency: string;
  current_period_start: string;
  current_period_end: string;
  grace_period_ends_at: string | null;
  cancel_at_period_end: boolean;
  data_preservation_locked: boolean;
  addon_modules: string[];
  created_at: string;
  updated_at: string;
}

export interface SubscriptionSummaryData {
  subscription: SubscriptionData;
  entitlements: EntitlementLimitsData & {
    id: string;
    organization_id: string;
    subscription_id: string;
  };
  usage: {
    active_branches: number;
    active_employees: number;
    monthly_ai_requests_used: number;
    registered_cameras: number;
    storage_used_mb: string;
  };
  grace_period_policy: string;
  data_preservation_notice: string;
}

export interface BillingEventData {
  id: string;
  organization_id: string;
  subscription_id: string;
  event_type: string;
  provider: string;
  idempotency_key: string;
  amount: string | null;
  currency: string;
  status: string;
  actor_user_id: string | null;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface CheckoutSessionData {
  billing_event_id: string;
  provider: PaymentProviderCode;
  status: "provider_unconfigured" | "ready";
  checkout_url: string | null;
  idempotent_replay: boolean;
  detail: string;
}

export const fetchBillingPlans = (signal?: AbortSignal) =>
  apiRequest<PlanCatalogResponseData>("/billing/plans", { signal });

export const fetchSubscriptionSummary = (signal?: AbortSignal) =>
  apiRequest<SubscriptionSummaryData>("/billing/subscription", { signal });

export const changeSubscriptionPlan = (payload: {
  plan_code: PlanCode;
  billing_cycle: "monthly" | "annual";
  payment_provider: PaymentProviderCode;
  addon_modules: Array<"smart_vision" | "supplier_portal" | "automations">;
  idempotency_key: string;
}) =>
  apiRequest<SubscriptionSummaryData>("/billing/subscription/plan", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const initiateBillingCheckout = (payload: {
  plan_code: PlanCode;
  billing_cycle: "monthly" | "annual";
  payment_provider: PaymentProviderCode;
  currency: string;
  idempotency_key: string;
}) =>
  apiRequest<CheckoutSessionData>("/billing/checkout", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchBillingEvents = (signal?: AbortSignal) =>
  apiRequest<BillingEventData[]>("/billing/events", { signal });
