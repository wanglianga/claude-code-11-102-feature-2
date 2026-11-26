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
}

export interface TaskView {
  task_id: number
  status: string
  script_ref: string
  mode: string
  estimated_minutes: number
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
