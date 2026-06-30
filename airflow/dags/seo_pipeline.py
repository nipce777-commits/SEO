from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.operators.empty import EmptyOperator
from seo_bot.orchestrator import (
    run_crawler,
    run_competitor_crawl,
    run_technical_audit,
    run_keyword_analysis,
    run_content_generation,
    run_link_builder,
    run_rank_tracking,
    run_growth_brain,
    run_learning,
)

DEFAULT_ARGS = {
    "owner": "seo_bot",
    "depends_on_past": False,
    "start_date": datetime(2026, 1, 1),
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}


def is_sunday(**kwargs):
    return "run_weekly_tasks" if datetime.utcnow().weekday() == 6 else "skip_weekly_tasks"


with DAG(
    dag_id="seo_bot_pipeline",
    default_args=DEFAULT_ARGS,
    schedule_interval="@daily",
    catchup=False,
    tags=["seo", "automation"],
) as dag:

    technical_audit = PythonOperator(
        task_id="technical_audit",
        python_callable=run_technical_audit,
    )

    crawl_site = PythonOperator(
        task_id="crawl_site",
        python_callable=run_crawler,
    )

    weekly_decision = BranchPythonOperator(
        task_id="weekly_decision",
        python_callable=is_sunday,
    )

    run_weekly_tasks = EmptyOperator(task_id="run_weekly_tasks")
    skip_weekly_tasks = EmptyOperator(task_id="skip_weekly_tasks")

    crawl_competitors = PythonOperator(
        task_id="crawl_competitors",
        # Competitor list is discovered by the brain over time; start empty.
        python_callable=lambda: run_competitor_crawl([]),
    )

    keyword_analysis = PythonOperator(
        task_id="keyword_analysis",
        python_callable=run_keyword_analysis,
    )

    content_generation = PythonOperator(
        task_id="content_generation",
        python_callable=run_content_generation,
    )

    link_builder = PythonOperator(
        task_id="link_builder",
        python_callable=run_link_builder,
    )

    rank_tracking = PythonOperator(
        task_id="rank_tracking",
        python_callable=run_rank_tracking,
    )

    # The strategic brain (Claude) decides + proposes/executes gated actions,
    # then the learning step correlates actions with rank movement.
    growth_brain = PythonOperator(
        task_id="growth_brain",
        python_callable=run_growth_brain,
    )

    learning = PythonOperator(
        task_id="learning",
        python_callable=run_learning,
    )

    technical_audit >> crawl_site >> weekly_decision
    weekly_decision >> run_weekly_tasks >> crawl_competitors >> keyword_analysis
    weekly_decision >> skip_weekly_tasks >> keyword_analysis
    keyword_analysis >> content_generation >> link_builder >> rank_tracking
    rank_tracking >> growth_brain >> learning
