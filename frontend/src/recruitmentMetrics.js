/* ------------------------------------------------------------------ */
/* Recruitment overview derivations                                    */
/*                                                                     */
/* Every value here comes from the existing /api/jobs and              */
/* /api/candidates payloads. Nothing is estimated or invented.         */
/* ------------------------------------------------------------------ */

export const REQUISITION_STATUSES = [
  { id: "pending", label: "Pending" },
  { id: "approved", label: "Approved" },
  { id: "rejected", label: "Rejected" },
];

function asArray(value) {
  return Array.isArray(value) ? value : [];
}

function skillList(value) {
  if (Array.isArray(value)) return value;
  if (typeof value === "string") return value.split(",");
  return [];
}

function skillKey(value) {
  return String(value || "").trim().toLowerCase();
}

function skillLabel(value) {
  return String(value || "").trim();
}

export function isApprovedJob(job) {
  return Boolean(job) && job.status === "approved";
}

export function countOpenPositions(jobs) {
  return asArray(jobs).filter(isApprovedJob).length;
}

export function sumApplicationsOnOpenRoles(jobs) {
  return asArray(jobs)
    .filter(isApprovedJob)
    .reduce((total, job) => {
      const count = Number(job.applicants);
      return total + (Number.isFinite(count) && count > 0 ? Math.trunc(count) : 0);
    }, 0);
}

export function getRequisitionStatusCounts(jobs) {
  const counts = { pending: 0, approved: 0, rejected: 0, total: 0 };

  asArray(jobs).forEach((job) => {
    if (job && Object.prototype.hasOwnProperty.call(counts, job.status)) {
      counts[job.status] += 1;
      counts.total += 1;
    }
  });

  return counts;
}

export function getRecentRequisitions(jobs, limit = 4) {
  const max = Math.max(0, Number(limit) || 0);

  return asArray(jobs)
    .map((job, index) => ({
      job,
      index,
      time: job && job.created_at ? Date.parse(job.created_at) : NaN,
    }))
    .sort((a, b) => {
      const aValid = Number.isFinite(a.time);
      const bValid = Number.isFinite(b.time);
      if (aValid && bValid && a.time !== b.time) return b.time - a.time;
      if (aValid !== bValid) return aValid ? -1 : 1;
      return a.index - b.index;
    })
    .slice(0, max)
    .map((entry) => entry.job);
}

export function getHiringDemandVsTalent(jobs, candidates, limit = 5) {
  const demand = new Map();

  asArray(jobs)
    .filter(isApprovedJob)
    .forEach((job) => {
      const seen = new Set();
      skillList(job.required_skills).forEach((rawSkill) => {
        const key = skillKey(rawSkill);
        if (!key || seen.has(key)) return;
        seen.add(key);

        const entry = demand.get(key) || {
          skill: skillLabel(rawSkill),
          roles: 0,
          profiles: 0,
        };
        entry.roles += 1;
        demand.set(key, entry);
      });
    });

  asArray(candidates).forEach((candidate) => {
    const seen = new Set();
    skillList(candidate && candidate.skills).forEach((rawSkill) => {
      const key = skillKey(rawSkill);
      if (!key || seen.has(key)) return;
      seen.add(key);

      const entry = demand.get(key);
      if (entry) entry.profiles += 1;
    });
  });

  return Array.from(demand.values())
    .sort((a, b) => {
      if (b.roles !== a.roles) return b.roles - a.roles;
      if (b.profiles !== a.profiles) return b.profiles - a.profiles;
      return a.skill.localeCompare(b.skill);
    })
    .slice(0, Math.max(0, Number(limit) || 0));
}

export function formatRequisitionDate(value) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
