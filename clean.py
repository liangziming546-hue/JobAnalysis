"""Clean the Stapply AI job snapshot and prepare features for Spark."""
import argparse
from pathlib import Path
import pandas as pd

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/cleaned"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    def read(name):
        return pd.read_csv(args.input_dir / name, keep_default_na=False,
                           na_values=[""], low_memory=False)

    def save(df, name):
        df.to_csv(args.output_dir / name, index=False, encoding="utf-8-sig")

    j = read("ai_jobs.csv")
    s = read("job_skills.csv")
    t = read("skills_taxonomy.csv")
    original = len(j)
    missing = j.isna().sum()
    save(pd.DataFrame({"column": missing.index, "missing_count": missing.values,
                       "missing_pct": (missing.values / original * 100).round(2)}),
         "missing_report.csv")

    # Remove exact duplicates; conflicting keys must be inspected, not silently dropped.
    j = j.drop_duplicates().copy()
    s = s.drop_duplicates().copy()
    t = t.drop_duplicates().copy()
    assert j.job_id.notna().all() and j.job_id.is_unique, "Invalid job_id"
    assert not s.duplicated(["job_id", "skill"]).any(), "Conflicting skill tiers"
    assert t.canonical_name.is_unique, "Conflicting skill taxonomy"
    assert s.job_id.isin(j.job_id).all(), "Orphan job_skill records"
    assert s.skill.isin(t.canonical_name).all(), "Unmapped skills"
    assert s.requirement_tier.isin(["required", "preferred", "mentioned"]).all()

    cols = ["job_id", "job_title", "job_category", "ai_job_type", "company_name",
            "country_code", "country_name", "city", "work_arrangement",
            "employment_type", "seniority_level", "education_minimum",
            "experience_min_years", "experience_max_years", "date_posted",
            "date_collected", "job_status", "salary_disclosed",
            "annual_salary_min_usd", "annual_salary_max_usd", "annual_salary_mid_usd",
            "salary_quality_flag", "annualization_assumed", "skill_count",
            "source_platform"]
    j = j[cols].copy()

    for c in ["country_code", "country_name", "city", "employment_type",
              "seniority_level", "education_minimum"]:
        j[c] = j[c].astype("string").str.strip().replace("", pd.NA).fillna("Unknown")

    for c in ["date_posted", "date_collected"]:
        j[c] = pd.to_datetime(j[c], errors="coerce").dt.strftime("%Y-%m-%d")

    j["is_active"] = j.job_status.eq("active").astype(int)

    # A title-inferred level is only a proxy, not proof of graduate eligibility.
    j["career_stage"] = "Unknown"
    j.loc[j.seniority_level.isin(["intern", "entry"]), "career_stage"] = "Intern/Entry"
    j.loc[j.seniority_level.isin(["mid", "senior", "lead", "executive"]),
          "career_stage"] = "Other stated level"
    exp = pd.to_numeric(j.experience_min_years, errors="coerce")
    j["experience_group"] = pd.cut(exp, bins=[-1, 0, 2, 5, 10, float("inf")],
                                   labels=["0", "1-2", "3-5", "6-10", "11+"]
                                   ).astype("string").fillna("Unknown")

    # Retain all jobs. Salary filtering affects only salary analysis.
    lo, hi, mid = (pd.to_numeric(j[c], errors="coerce") for c in
                   ["annual_salary_min_usd", "annual_salary_max_usd", "annual_salary_mid_usd"])
    valid = (j.salary_disclosed.eq(True) & j.salary_quality_flag.isna()
             & lo.gt(0) & hi.ge(lo) & mid.between(lo, hi))
    j["salary_valid"] = valid.astype(int)
    j["salary_usd_for_analysis"] = mid.where(valid)
    # Mark extreme values, but do not silently discard plausible high salaries.
    q1, q3 = mid[valid].quantile([.25, .75])
    iqr = q3 - q1
    j["salary_iqr_outlier"] = (valid & ((mid < q1-1.5*iqr) |
                                         (mid > q3+1.5*iqr))).astype(int)

    # Skill long table: use supplied taxonomy rather than re-extract unavailable descriptions.
    s = s.merge(t[["canonical_name", "category", "is_technical_skill"]],
                left_on="skill", right_on="canonical_name", how="left",
                validate="many_to_one").drop(columns="canonical_name")
    s["is_technical_focus"] = (s.is_technical_skill.eq(True)
                                & s.category.ne("soft_skills")).astype(int)
    s["is_required"] = s.requirement_tier.eq("required").astype(int)

    counts = s.groupby("job_id").size()
    assert j.skill_count.eq(j.job_id.map(counts).fillna(0)).all(), "Skill counts differ"
    required = s[s.is_required.eq(1) & s.is_technical_focus.eq(1)].copy()
    j["required_technical_skill_count"] = (
        j.job_id.map(required.groupby("job_id").size()).fillna(0).astype(int))
    j["has_extracted_skills"] = j.skill_count.gt(0).astype(int)

    save(j, "jobs_clean.csv")
    save(s, "skills_clean.csv")
    save(required, "required_technical_skills.csv")

    metrics = {
        "original_jobs": original,
        "clean_jobs": len(j),
        "active_jobs": int(j.is_active.sum()),
        "job_categories": j.job_category.nunique(),
        "jobs_with_extracted_skills": int(j.has_extracted_skills.sum()),
        "skill_records": len(s),
        "required_skill_records": int(s.is_required.sum()),
        "required_technical_skill_records": len(required),
        "jobs_with_required_technical_skills": required.job_id.nunique(),
        "salary_disclosed": int(j.salary_disclosed.sum()),
        "salary_valid": int(j.salary_valid.sum()),
        "salary_valid_us": int((valid & j.country_code.eq("US")).sum()),
        "salary_iqr_outliers": int(j.salary_iqr_outlier.sum()),
        "intern_or_entry": int(j.career_stage.eq("Intern/Entry").sum()),
        "unknown_seniority": int(j.career_stage.eq("Unknown").sum()),
    }
    report = pd.DataFrame(list(metrics.items()), columns=["metric", "value"])
    save(report, "cleaning_report.csv")
    print(report.to_string(index=False))
    print("Saved to:", args.output_dir.resolve())

if __name__ == "__main__":
    main()
