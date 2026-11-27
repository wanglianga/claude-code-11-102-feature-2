export type Role =
  | 'DISPATCHER'
  | 'REVIEWER'
  | 'ADJUDICATOR'
  | 'PUBLICATION_REVIEWER'
  | 'CANDIDATE'

export interface SessionUser {
  id: number
  username: string
  display_name: string
  role: Role
  capabilities: string[]
}

export interface DemoAccount {
  username: string
  label?: string
  role?: string
  candidate_no?: string
}

export interface PointSpec {
  point_key: string
  title: string
  criteria: string
  max_score: string
  step: string
  estimated_minutes?: number
}

export interface PointState {
  point_key: string
  title: string
  max_score: string
  step: string
  criteria?: string
  estimated_minutes?: number
  status: string
  source: string | null
  mean_exact: string | null
  effective_score: string | null
  dispute_id: number | null
  material_status?: 'COMPLETE' | 'BLOCKED'
  block_reason?: string | null
  page_refs?: number[]
  missing_pages?: number[]
  unconfirmed_pages?: number[]
  material_revision?: number
}

export interface TaskSummary {
  task_id: number
  task_no?: number
  slot: string
  mode: string
  point_key: string | null
  covered_points: string[]
  status: string
  status_label?: string
  reviewer_user_id?: number | null
  reviewer_name?: string | null
  estimated_minutes: number
  replaces_task_id?: number | null
  cancel_reason?: string | null
}

export interface ScriptRow {
  script_id: number
  script_ref: string
  subject: string
  rubric: string
  mode: string | null
  status: string
  status_label: string
  ready: boolean
  unresolved: string[]
}

export interface Estimate {
  mode: string
  mode_label: string
  task_count: number
  reviewer_slots: number
  completion_minutes: number
  per_task_minutes: number | Record<string, number>
  point_estimates: Record<string, number>
  point_titles?: Record<string, string>
  eligible_shortfalls: string[]
}

export interface ScriptDetail {
  script_id: number
  script_ref: string
  subject: string
  subject_id: number
  rubric: { id: number; name: string; diff_threshold: string; points: PointSpec[] }
  status: string
  state: { points: PointState[]; unresolved: string[]; ready: boolean }
  plan: { id: number; mode: string; estimate: Estimate } | null
  estimates: { whole: Estimate; split: Estimate } | null
  tasks: TaskSummary[]
  answer_excerpt: string
}

export interface ReviewerOption {
  user_id: number
  display_name: string
  person_id: number
  qualified_points: { subject_id: number; point_key: string }[]
  active_tasks: number
}

export interface AdjudicatorOption {
  user_id: number
  display_name: string
  role: string
  person_id: number
  qualified_points: string[]
}

export interface DisputeRow {
  dispute_id: number
  script_id: number
  script_ref: string
  point_key: string
  point_title: string | null
  status: string
  score_a: string
  score_b: string
  diff: string
  range_min: string
  range_max: string | null
  adjudicator_user_id: number | null
  created_at: string | null
}

export interface ReviewItemView extends PointSpec {
  excerpt: string
  page_refs?: number[]
  material_status?: 'COMPLETE' | 'BLOCKED'
  block_reason?: string | null
  missing_pages?: number[]
  unconfirmed_pages?: number[]
}

export interface TaskView {
  task_id: number
  status: string
  script_ref: string
  mode: string
  estimated_minutes: number
  is_rereview?: boolean
  items: ReviewItemView[]
  draft_items: { point_key: string; score: string | null; comment: string }[]
  submitted: boolean
  own_submission_status: string | null
  own_submission: { point_key: string; score: string; comment: string }[] | null
  peer_visibility: {
    point_key: string
    peer_visible: boolean
    peers: { anonymous_label: string; score: string; comment: string }[]
  }[]
  anonymous_labels: string[]
}

export interface PublicationOverviewRow {
  script_id: number
  script_ref: string
  ready: boolean
  unresolved: string[]
  publication: {
    id: number
    status: string
    exact_total: string
    published_score: number
    explanation: string
    approved_at: string | null
    invalidated_reason: string | null
  } | null
}

export interface Preview {
  script_id: number
  ready: boolean
  points?: PointState[]
  exact_total?: string
  published_score?: number
  rounding_note?: string
  snapshot_hash?: string
  unresolved?: string[]
  message?: string
}

// ---------------------------------------------------------------------------
// Missing-page supplement & custody
// ---------------------------------------------------------------------------
export interface MaterialPointStatus {
  point_key: string
  material_status: 'COMPLETE' | 'BLOCKED'
  block_reason: string | null
  page_refs: number[]
  missing_pages: number[]
  unconfirmed_pages: number[]
  start_page?: number | null
  end_page?: number | null
  requires_continuity?: boolean
}

export interface TaskMaterialView {
  points: MaterialPointStatus[]
  open_cases: {
    case_id: number
    status: string
    scope: string
    missing_page_nos: number[]
    affected_point_keys: string[]
    opened_at: string | null
  }[]
}

export interface PageImageDetail {
  image_id: number
  scan_image_ref: string
  scan_barcode: string | null
  volume_no: string | null
  content_hash: string
  content_excerpt: string | null
  status: string
  sequence_no: number
  scanned_at: string | null
}

export interface CasePage {
  page_id: number
  physical_page_no: number
  status: string
  accepted_image: PageImageDetail | null
  quarantined_image: PageImageDetail | null
}

export interface CustodyEvent {
  event_id: number
  action: string
  actor_user_id: number | null
  place: string | null
  detail: Record<string, unknown>
  created_at: string | null
}

export interface CustodyAnomaly {
  anomaly_id: number
  kind: string
  detail: Record<string, unknown>
  status: string
  raised_at: string | null
  resolved_at: string | null
  resolution_note: string | null
}

export interface WorkOrder {
  work_order_id: number
  case_id: number
  package_id: number
  status: string
  scope: string | null
  barcode: string
  package_barcode: string | null
  volume_no: string
  package_volume_no: string | null
  page_count: number
  prior_seal_no: string | null
  reissued_seal_no: string | null
  retrieved_barcode: string | null
  retrieved_volume_no: string | null
  retrieved_seal_no: string | null
  retrieved_page_count: number | null
  pages_confirmed: boolean
  paper_returned: boolean
  sealed: boolean
  cap_granted: boolean
  scanner_user_id: number | null
  scanner_name: string | null
  missing_page_nos: number[]
  events: CustodyEvent[]
  anomalies: CustodyAnomaly[]
}

export interface ConfirmationRow {
  confirmation_id: number
  page_id: number
  image_id: number
  outcome: string
  link_outcome: string
  reason: string
  affects_points: string[]
  confirmed_by: number
  created_at: string | null
}

export interface SupplementCase {
  case_id: number
  script_id: number
  script_code: string | null
  package_id: number
  package_no: number | null
  barcode: string | null
  volume_no: string | null
  current_seal_no: string | null
  scope: string
  status: string
  reason: string
  missing_page_nos: number[]
  affected_point_keys: string[]
  opened_at: string | null
  closed_at: string | null
  close_note: string | null
  pages: CasePage[]
  work_order: WorkOrder | null
  confirmations: ConfirmationRow[]
  anomalies: CustodyAnomaly[]
}

export interface PendingScan {
  image_id: number
  case_id: number | null
  package_id: number
  package_barcode: string | null
  package_volume_no: string | null
  physical_page_no: number
  scope: string | null
  original_image: PageImageDetail | null
  new_image: PageImageDetail | null
  cited_by_points: string[]
  adjacent_pages: {
    physical_page_no: number
    status: string
    scan_image_ref: string | null
    content_excerpt: string | null
    sequence_no: number | null
  }[]
}

export interface ScannerAssignment {
  work_order_id: number
  case_id: number
  package_id: number
  package_barcode: string | null
  package_volume_no: string | null
  scope: string | null
  status: string
  allowed_pages: number[]
  pages: CasePage[]
}
