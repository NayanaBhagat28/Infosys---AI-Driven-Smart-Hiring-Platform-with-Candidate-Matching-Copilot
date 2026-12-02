import {
  AlertCircle, ArrowUpRight, Briefcase, Building2, CheckCircle2, Clock,
  MapPin, RefreshCw, Sparkles, Users, XCircle,
} from "lucide-react";
import { Badge, Button, EmptyState, Skeleton, SkeletonRows } from "./components/ui";
import {
  REQUISITION_STATUSES,
  countOpenPositions,
  formatRequisitionDate,
  getHiringDemandVsTalent,
  getRecentRequisitions,
  getRequisitionStatusCounts,
  sumApplicationsOnOpenRoles,
} from "./recruitmentMetrics";

const STATUS_ICONS = {
  pending: Clock,
  approved: CheckCircle2,
  rejected: XCircle,
};

function RecruitmentOverview({
  jobs = [],
  candidates = [],
  totalCandidates = 0,
  loading = false,
  error = "",
  talentError = "",
  onRetry,
  onRetryTalent,
  onViewJobs,
}) {
  const safeJobs = Array.isArray(jobs) ? jobs : [];
  const safeCandidates = Array.isArray(candidates) ? candidates : [];
  const openPositions = countOpenPositions(safeJobs);
  const applications = sumApplicationsOnOpenRoles(safeJobs);
  const statusCounts = getRequisitionStatusCounts(safeJobs);
  const recent = getRecentRequisitions(safeJobs, 4);
  const demand = getHiringDemandVsTalent(safeJobs, safeCandidates, 5);
  const demandScale = Math.max(1, ...demand.flatMap((item) => [item.roles, item.profiles]));
  const profileCount = Number(totalCandidates) || safeCandidates.length;
  const talentUnavailable = Boolean(talentError) && safeCandidates.length === 0;
  const hasJobs = safeJobs.length > 0;
  const initialLoading = loading && !hasJobs;
  const blockingError = Boolean(error) && !hasJobs;
  const inlineError = Boolean(error) && hasJobs;

  return (
    <section
      className="recruit-overview"
      aria-labelledby="recruit-overview-title"
      aria-busy={loading ? "true" : undefined}
    >
      <header className="recruit-head">
        <div className="recruit-head-main">
          <span className="ed-kicker"><Sparkles size={12} /> Recruitment overview</span>
          <h2 className="ed-h2" id="recruit-overview-title">Hiring at a glance</h2>
          <p className="recruit-sub">
            Requisition and application signals from the jobs and talent visible to your role.
          </p>
        </div>
        {onViewJobs ? (
          <div className="recruit-head-actions">
            <Button size="sm" variant="secondary" Icon={ArrowUpRight} onClick={onViewJobs}>
              Open jobs board
            </Button>
          </div>
        ) : null}
      </header>

      {blockingError ? (
        <div className="recruit-state" role="alert">
          <span className="recruit-state-icon"><AlertCircle size={20} /></span>
          <div className="recruit-state-body">
            <strong>Recruitment data unavailable</strong>
            <p>{error}</p>
          </div>
          {onRetry ? (
            <Button
              size="sm"
              variant="secondary"
              Icon={RefreshCw}
              onClick={onRetry}
              disabled={loading}
            >
              {loading ? "Retrying..." : "Retry"}
            </Button>
          ) : null}
        </div>
      ) : initialLoading ? (
        <>
          <div className="recruit-summary recruit-summary-loading" aria-busy="true">
            <div className="recruit-metrics">
              {[0, 1].map((index) => (
                <div className="recruit-skeleton-metric" key={index}>
                  <Skeleton className="recruit-sk-icon" />
                  <div className="recruit-skeleton-copy">
                    <Skeleton className="recruit-sk-line short" />
                    <Skeleton className="recruit-sk-value" />
                    <Skeleton className="recruit-sk-line" />
                  </div>
                </div>
              ))}
            </div>
            <div className="recruit-status recruit-status-loading">
              <div className="recruit-status-head">
                <Skeleton className="recruit-sk-line short" />
                <Skeleton className="recruit-sk-line tiny" />
              </div>
              {[0, 1, 2].map((index) => (
                <div className="recruit-status-skeleton-row" key={index}>
                  <Skeleton className="recruit-sk-dot" />
                  <Skeleton className="recruit-sk-line short" />
                  <Skeleton className="recruit-sk-track" />
                  <Skeleton className="recruit-sk-count" />
                </div>
              ))}
            </div>
          </div>
          <div className="recruit-bento">
            <section className="ed-panel recruit-demand">
              <SkeletonRows rows={5} />
            </section>
            <section className="ed-panel recruit-recent">
              <SkeletonRows rows={4} />
            </section>
          </div>
        </>
      ) : (
        <>
          {inlineError ? (
            <div className="recruit-inline-error" role="alert">
              <AlertCircle size={15} />
              <span>Could not refresh recruitment data. Showing the last loaded view.</span>
              {onRetry ? (
                <button type="button" className="recruit-inline-action" onClick={onRetry} disabled={loading}>
                  {loading ? "Retrying..." : "Retry"}
                </button>
              ) : null}
            </div>
          ) : null}

          <div className="recruit-summary">
            <div className="recruit-metrics">
              <div className="recruit-metric">
                <span className="recruit-metric-icon"><Briefcase size={18} /></span>
                <div className="recruit-metric-body">
                  <span className="recruit-metric-label">Open positions</span>
                  <strong className="recruit-metric-value">{openPositions}</strong>
                  <span className="recruit-metric-hint">Approved requisitions</span>
                </div>
              </div>
              <div className="recruit-metric">
                <span className="recruit-metric-icon tone-ai"><Users size={18} /></span>
                <div className="recruit-metric-body">
                  <span className="recruit-metric-label">Applications</span>
                  <strong className="recruit-metric-value">{applications}</strong>
                  <span className="recruit-metric-hint">Applicant records on open roles</span>
                </div>
              </div>
            </div>

            <div className="recruit-status">
              <div className="recruit-status-head">
                <span className="ed-kicker">Requisition status</span>
                <span className="recruit-status-total">{statusCounts.total} visible</span>
              </div>
              {REQUISITION_STATUSES.map((status) => {
                const Icon = STATUS_ICONS[status.id] || Clock;
                const count = statusCounts[status.id] || 0;
                const width = statusCounts.total
                  ? Math.round((count / statusCounts.total) * 100)
                  : 0;
                return (
                  <div
                    className="recruit-status-row"
                    key={status.id}
                    aria-label={status.label + ": " + count}
                  >
                    <span className={"recruit-status-icon tone-" + status.id}>
                      <Icon size={14} />
                    </span>
                    <span className="recruit-status-label">{status.label}</span>
                    <span className="recruit-status-track" aria-hidden="true">
                      <i className={"tone-" + status.id} style={{ width: width + "%" }} />
                    </span>
                    <b className="recruit-status-count">{count}</b>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="recruit-bento">
            <section className="ed-panel recruit-demand">
              <header className="ed-panel-head recruit-panel-head">
                <div>
                  <span className="ed-kicker">Demand vs supply</span>
                  <h3 className="ed-h3">Hiring demand vs available talent</h3>
                  <p className="ed-panel-sub">
                    {talentUnavailable
                      ? "Required skills across approved roles, compared with skills listed in your talent library."
                      : <>Required skills across approved roles, compared with skills listed in{" "}
                        {profileCount} parsed {profileCount === 1 ? "profile" : "profiles"}.</>}
                  </p>
                </div>
              </header>

              {talentError ? (
                <div
                  className={"recruit-inline-note" + (talentUnavailable ? " is-alert" : "")}
                  role={talentUnavailable ? "alert" : "status"}
                >
                  <AlertCircle size={14} />
                  <span>
                    {talentUnavailable
                      ? "Talent library unavailable. Demand counts are live; supply counts are hidden."
                      : "Talent counts may be out of date."}
                  </span>
                  {onRetryTalent ? (
                    <button type="button" className="recruit-inline-action" onClick={onRetryTalent}>
                      Retry
                    </button>
                  ) : null}
                </div>
              ) : null}

              {demand.length === 0 ? (
                <EmptyState
                  Icon={Sparkles}
                  title={openPositions === 0 ? "No open roles yet" : "No required skills yet"}
                  text={openPositions === 0
                    ? "Approve a requisition to compare hiring demand with the talent in your library."
                    : "Add required skills to an approved requisition to see demand and supply here."}
                />
              ) : (
                <>
                  <div className="recruit-demand-legend" aria-hidden="true">
                    <span><i className="demand" /> Roles requiring</span>
                    <span><i className="supply" /> Profiles listing</span>
                  </div>
                  <div className="recruit-demand-list">
                    {demand.map((item) => (
                      <div className="recruit-demand-row" key={item.skill}>
                        <div className="recruit-demand-top">
                          <span className="recruit-demand-skill" title={item.skill}>{item.skill}</span>
                          <span className="recruit-demand-counts">
                            <b>{item.roles}</b> {item.roles === 1 ? "role" : "roles"}
                            <em>·</em>
                            <b>{talentUnavailable ? "\u2014" : item.profiles}</b>{" "}
                            {talentUnavailable ? "profiles hidden" : item.profiles === 1 ? "profile" : "profiles"}
                          </span>
                        </div>
                        <div className="recruit-demand-bars">
                          <span className="recruit-demand-bar demand">
                            <i style={{ width: Math.round((item.roles / demandScale) * 100) + "%" }} />
                          </span>
                          <span className={"recruit-demand-bar supply" + (talentUnavailable ? " is-muted" : "")}>
                            <i style={{ width: talentUnavailable ? "0%" : Math.round((item.profiles / demandScale) * 100) + "%" }} />
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                  <p className="recruit-note">
                    {safeCandidates.length === 0 && !talentError
                      ? "No candidate profiles are in the library yet. Supply counts will appear after resumes are parsed. "
                      : ""}
                    Counts are exact, case-insensitive skill-name matches. A listed skill does not by itself mean a candidate is qualified for the role.
                  </p>
                </>
              )}
            </section>

            <section className="ed-panel recruit-recent">
              <header className="ed-panel-head recruit-panel-head">
                <div>
                  <span className="ed-kicker">Latest requisitions</span>
                  <h3 className="ed-h3">Recent requisitions</h3>
                  <p className="ed-panel-sub">
                    Newest roles visible to your role, ordered by their created date.
                  </p>
                </div>
                {onViewJobs ? (
                  <button type="button" className="recruit-panel-link" onClick={onViewJobs}>
                    View all <ArrowUpRight size={12} />
                  </button>
                ) : null}
              </header>

              {recent.length === 0 ? (
                <EmptyState
                  Icon={Briefcase}
                  title="No requisitions yet"
                  text="Post a role to start building your recruitment overview."
                  action={onViewJobs ? (
                    <Button size="sm" variant="secondary" onClick={onViewJobs}>
                      Open jobs board
                    </Button>
                  ) : null}
                />
              ) : (
                <div className="recruit-recent-list">
                  {recent.map((job, index) => (
                    <article className="recruit-recent-item" key={job.job_id || "recent-" + index}>
                      <div className="recruit-recent-main">
                        <strong title={job.title || "Untitled role"}>
                          {job.title || "Untitled role"}
                        </strong>
                        <div className="recruit-recent-meta-line">
                          {job.department ? (
                            <span><Building2 size={12} /> {job.department}</span>
                          ) : null}
                          {job.city ? (
                            <span><MapPin size={12} /> {job.city}</span>
                          ) : null}
                          {!job.department && !job.city ? (
                            <span>Department and location not specified</span>
                          ) : null}
                        </div>
                      </div>
                      <div className="recruit-recent-side">
                        <Badge>{job.status || "unknown"}</Badge>
                        <time dateTime={job.created_at || undefined}>
                          {formatRequisitionDate(job.created_at)}
                        </time>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </section>
  );
}

export default RecruitmentOverview;
