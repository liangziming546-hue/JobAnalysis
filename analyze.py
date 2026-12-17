"""Analyze the cleaned AI job dataset with local PySpark (no HDFS needed)."""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault('PYSPARK_PYTHON', sys.executable)

from pyspark.sql import SparkSession, functions as F


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=Path('data/cleaned'))
    parser.add_argument('--output-dir', type=Path, default=Path('results'))
    parser.add_argument('--active-only', action='store_true', help='Analyze only active postings')
    parser.add_argument('--master', default='local[2]')
    args = parser.parse_args()
    for name in ('jobs_clean.csv', 'required_technical_skills.csv'):
        if not (args.input_dir / name).is_file():
            parser.error(f'Missing input: {args.input_dir / name}')
    args.output_dir.mkdir(parents=True, exist_ok=True)

    spark = (SparkSession.builder.appName('AIJobAnalysis')
             .master(args.master)
             .config('spark.sql.shuffle.partitions', '4')
             .config('spark.ui.enabled', 'false')
             .getOrCreate())
    spark.sparkContext.setLogLevel('WARN')

    def read(name):
        # A job title contains a newline; read quoted multiline fields correctly.
        # Read as strings first, then explicitly cast the numeric features.
        return (spark.read.option('header', True).option('multiLine', True)
                .option('quote', '"').option('escape', '"')
                .csv((args.input_dir / name).resolve().as_uri()))

    def save(df, name):
        # Only aggregated results are collected to the driver.
        df.toPandas().to_csv(args.output_dir / name, index=False, encoding='utf-8-sig')
        print('Saved:', name)

    def rate(num, den):
        return F.when(F.col(den) > 0, F.round(100.0 * F.col(num) / F.col(den), 2))

    def grouped_counts(df, group, field):
        counts = df.groupBy(group, field).agg(F.count('*').alias('jobs'))
        totals = df.groupBy(group).agg(F.count('*').alias('group_jobs'))
        return (counts.join(totals, group).withColumn('rate_pct', rate('jobs', 'group_jobs'))
                .orderBy(group, F.desc('jobs'), field))

    try:
        jobs = read('jobs_clean.csv').select(
            'job_id', 'job_category', 'country_name', 'country_code', 'career_stage',
            'education_minimum', 'experience_group', 'is_active', 'salary_valid',
            'salary_usd_for_analysis', 'salary_iqr_outlier',
            'required_technical_skill_count', 'has_extracted_skills')
        for col in ('is_active', 'salary_valid', 'salary_iqr_outlier',
                    'required_technical_skill_count', 'has_extracted_skills'):
            jobs = jobs.withColumn(col, F.col(col).cast('int'))
        jobs = jobs.withColumn('salary_usd_for_analysis', F.col('salary_usd_for_analysis').cast('double'))
        if args.active_only:
            jobs = jobs.filter(F.col('is_active') == 1)
        jobs = jobs.cache()
        total = jobs.count()
        if total == 0:
            raise ValueError('No job records after filtering')
        if jobs.filter(F.col('job_id').isNull()).count() or jobs.select('job_id').distinct().count() != total:
            raise ValueError('Missing or duplicate job_id in cleaned jobs')

        skills = (read('required_technical_skills.csv').select('job_id', 'skill')
                  .dropna().dropDuplicates(['job_id', 'skill'])
                  .join(jobs.select('job_id', 'job_category', 'career_stage'), 'job_id', 'inner')
                  .cache())

        # 1. Job demand and data coverage
        role = (jobs.groupBy('job_category').agg(
            F.count('*').alias('jobs'),
            F.sum(F.when(F.col('career_stage') == 'Intern/Entry', 1).otherwise(0)).alias('intern_entry_jobs'),
            F.sum(F.when(F.col('career_stage') != 'Unknown', 1).otherwise(0)).alias('known_stage_jobs'),
            F.sum(F.when(F.col('required_technical_skill_count') > 0, 1).otherwise(0)).alias('jobs_with_required_skills'))
            .withColumn('job_share_pct', F.round(100.0 * F.col('jobs') / total, 2))
            .withColumn('intern_entry_known_pct', rate('intern_entry_jobs', 'known_stage_jobs'))
            .withColumn('required_skill_coverage_pct', rate('jobs_with_required_skills', 'jobs'))
            .orderBy(F.desc('jobs'), 'job_category'))
        save(role, 'role_stats.csv')
        role.show(20, truncate=False)

        # 2. Geography: keep Unknown for transparency
        country = jobs.groupBy('country_name').count().withColumnRenamed('count', 'jobs')
        save(country.orderBy(F.desc('jobs'), 'country_name'), 'country_stats.csv')
        save(grouped_counts(jobs, 'job_category', 'country_name'), 'role_country_stats.csv')

        # 3. Required technical skills: each skill counts at most once per job.
        # Denominators are all job records in the corresponding group.
        overall = (skills.groupBy('skill').agg(F.countDistinct('job_id').alias('jobs'))
                   .withColumn('rate_pct', F.round(100.0 * F.col('jobs') / total, 2))
                   .orderBy(F.desc('jobs'), 'skill'))
        save(overall, 'skill_overall.csv')
        overall.show(10, truncate=False)

        role_skill = (skills.groupBy('job_category', 'skill')
                      .agg(F.countDistinct('job_id').alias('jobs'))
                      .join(role.select('job_category', F.col('jobs').alias('group_jobs')), 'job_category')
                      .withColumn('rate_pct', rate('jobs', 'group_jobs'))
                      .orderBy('job_category', F.desc('jobs'), 'skill'))
        save(role_skill, 'role_skill_stats.csv')

        # 4. Education and experience: never treat Unknown as zero/no requirement.
        save(grouped_counts(jobs, 'job_category', 'education_minimum'), 'education_stats.csv')
        save(grouped_counts(jobs, 'job_category', 'experience_group'), 'experience_stats.csv')

        # 5. Compare entry/internship with other stated levels, excluding Unknown.
        stage = (jobs.groupBy('career_stage').agg(F.count('*').alias('group_jobs'),
                 F.sum(F.when(F.col('required_technical_skill_count') > 0, 1).otherwise(0)).alias('jobs_with_required_skills'))
                 .withColumn('required_skill_coverage_pct', rate('jobs_with_required_skills', 'group_jobs')))
        save(stage.orderBy('career_stage'), 'stage_stats.csv')
        stage_skill = (skills.filter(F.col('career_stage') != 'Unknown')
                       .groupBy('career_stage', 'skill').agg(F.countDistinct('job_id').alias('jobs'))
                       .join(stage.select('career_stage', 'group_jobs'), 'career_stage')
                       .withColumn('rate_pct', rate('jobs', 'group_jobs'))
                       .orderBy('career_stage', F.desc('jobs'), 'skill'))
        save(stage_skill, 'stage_skill_stats.csv')

        # 6. Salary: US only; retain flagged IQR outliers, report sample sizes.
        us_salary = jobs.filter((F.col('country_code') == 'US') & (F.col('salary_valid') == 1)
                                & F.col('salary_usd_for_analysis').isNotNull())
        salary = (us_salary.groupBy('job_category').agg(
            F.count('*').alias('salary_n'),
            F.expr('percentile(salary_usd_for_analysis, 0.25)').alias('p25_usd'),
            F.expr('percentile(salary_usd_for_analysis, 0.5)').alias('median_usd'),
            F.expr('percentile(salary_usd_for_analysis, 0.75)').alias('p75_usd'),
            F.sum('salary_iqr_outlier').alias('iqr_outliers'))
            .withColumn('low_sample', (F.col('salary_n') < 20).cast('int'))
            .orderBy(F.desc('salary_n'), 'job_category'))
        save(salary, 'us_salary_stats.csv')

        metrics = [('scope', 'active_only' if args.active_only else 'all_records'),
                   ('jobs', str(total)), ('categories', str(jobs.select('job_category').distinct().count())),
                   ('required_technical_skill_records', str(skills.count())),
                   ('jobs_with_required_technical_skills', str(skills.select('job_id').distinct().count())),
                   ('intern_entry_jobs', str(jobs.filter(F.col('career_stage') == 'Intern/Entry').count())),
                   ('us_valid_salary_jobs', str(us_salary.count()))]
        report = spark.createDataFrame(metrics, ['metric', 'value'])
        save(report, 'analysis_report.csv')
        report.show(truncate=False)
        print('Analysis complete:', args.output_dir.resolve())
    finally:
        spark.stop()


if __name__ == '__main__':
    main()
