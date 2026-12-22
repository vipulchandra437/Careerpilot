from dataclasses import dataclass, field


@dataclass
class Skill:
    name: str
    source: str  # "github", "resume", "linkedin"
    confidence: str  # "high", "medium", "low"


@dataclass
class Conflict:
    skill: str
    github_signal: str | None = None
    resume_signal: str | None = None
    linkedin_signal: str | None = None
    resolution: str = ""


@dataclass
class MergedProfile:
    skills: list[Skill] = field(default_factory=list)
    experience: list[dict] = field(default_factory=list)
    education: list[dict] = field(default_factory=list)
    projects: list[dict] = field(default_factory=list)
    languages_used: dict = field(default_factory=dict)
    conflicts: list[Conflict] = field(default_factory=list)


def _merge_skills(
    github_skills: dict,
    resume_skills: list[str],
    linkedin_skills: list[str],
) -> tuple[list[Skill], list[Conflict]]:
    """Merge skills from all sources with priority: GitHub > resume > LinkedIn."""
    merged = {}
    conflicts = []

    # GitHub languages (highest confidence - actual code activity)
    for lang, bytes_count in github_skills.items():
        normalized = lang.lower().strip()
        merged[normalized] = Skill(name=normalized, source="github", confidence="high")

    # Resume skills (medium confidence - claimed but verified by document)
    for skill in resume_skills:
        normalized = skill.lower().strip()
        if normalized in merged:
            # Skill exists in both GitHub and resume - no conflict, higher confidence
            merged[normalized].confidence = "high"
        else:
            merged[normalized] = Skill(name=normalized, source="resume", confidence="medium")

    # LinkedIn skills (lowest confidence - self-reported)
    for skill in linkedin_skills:
        normalized = skill.lower().strip()
        if normalized in merged:
            # Multiple positive sources reinforce one another; they are not a conflict.
            # Keep the highest-confidence source selected above.
            pass
        else:
            merged[normalized] = Skill(name=normalized, source="linkedin", confidence="low")

    return list(merged.values()), conflicts


def _detect_conflicts(
    github_data: dict | None,
    resume_data: dict | None,
    linkedin_data: dict | None,
) -> list[Conflict]:
    """Return only explicit contradictions between source records.

    A missing mention is not contradictory evidence: resumes, GitHub, and LinkedIn
    have different purposes and naturally cover different skills. The current
    source schemas contain no explicit negative skill assertions, so there are no
    skill conflicts to report here.
    """
    return []


def compute_merge(
    github_data: dict | None,
    resume_data: dict | None,
    linkedin_data: dict | None,
    profile_data: dict | None = None,
) -> MergedProfile:
    """Merge data from all sources. Priority: GitHub activity > resume/manual > LinkedIn tags."""
    github_skills = github_data.get("languages", {}) if github_data else {}
    resume_skills = resume_data.get("skills", []) if resume_data else []
    manual_skills = profile_data.get("skills", []) if isinstance(profile_data, dict) else []
    if isinstance(manual_skills, list):
        # Explicit manual profile_data.skills is authoritative for manual entries.
        # Keep resume-extracted skills too (they may exist alongside manual).
        seen = {str(s).lower().strip() for s in resume_skills if isinstance(s, str)}
        for s in manual_skills:
            if isinstance(s, str) and s.strip() and s.lower().strip() not in seen:
                resume_skills = [*resume_skills, s]
                seen.add(s.lower().strip())
    linkedin_skills = linkedin_data.get("skills", []) if linkedin_data else []

    skills, skill_conflicts = _merge_skills(github_skills, resume_skills, linkedin_skills)
    source_conflicts = _detect_conflicts(github_data, resume_data, linkedin_data)

    # Merge experience from resume (primary source) + manual profile_data
    experience = list(resume_data.get("experience", [])) if resume_data else []
    for item in (profile_data.get("experience") or []) if isinstance(profile_data, dict) else []:
        if isinstance(item, dict) and item not in experience:
            experience.append(item)

    # Merge education from resume (primary source) + manual profile_data
    education = list(resume_data.get("education", [])) if resume_data else []
    for item in (profile_data.get("education") or []) if isinstance(profile_data, dict) else []:
        if isinstance(item, dict) and item not in education:
            education.append(item)

    # Merge projects from resume + manual profile_data
    projects = list(resume_data.get("projects", [])) if resume_data else []
    for item in (profile_data.get("projects") or []) if isinstance(profile_data, dict) else []:
        if isinstance(item, dict) and item not in projects:
            projects.append(item)

    # Add GitHub repos as projects
    if github_data and github_data.get("repos"):
        for repo in github_data["repos"][:5]:  # Top 5 repos
            projects.append({
                "name": repo.get("name", ""),
                "description": repo.get("description", ""),
                "technologies": [repo.get("language")] if repo.get("language") else [],
                "source": "github",
            })

    return MergedProfile(
        skills=skills,
        experience=experience,
        education=education,
        projects=projects,
        languages_used=github_data.get("languages", {}) if github_data else {},
        conflicts=skill_conflicts + source_conflicts,
    )
