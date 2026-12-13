from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

with DAG(
    dag_id="hello_world",
    schedule="@daily",
    catchup=False,
    start_date=datetime(2026,12,1),
    tags=["learning"],
) as dag:
    say_hello = BashOperator(
        task_id="say_hello",
        bash_command='echo "Current date: $(date) | Hello from Dota 2 Meta ETL pipline"',
    )