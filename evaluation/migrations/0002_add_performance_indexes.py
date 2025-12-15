"""
Add database indexes for performance optimization.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('evaluation', '0001_initial'),
    ]

    operations = [
        # Add indexes for ExamResult model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_examresult_total_score ON evaluation_examresult(total_score);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_examresult_total_score;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_examresult_percentage ON evaluation_examresult(percentage);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_examresult_percentage;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_examresult_grade ON evaluation_examresult(grade);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_examresult_grade;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_examresult_is_shortlisted ON evaluation_examresult(is_shortlisted);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_examresult_is_shortlisted;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_examresult_shortlist_rank ON evaluation_examresult(shortlist_rank);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_examresult_shortlist_rank;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_examresult_evaluation_complete ON evaluation_examresult(evaluation_complete);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_examresult_evaluation_complete;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_examresult_generated_at ON evaluation_examresult(generated_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_examresult_generated_at;"
        ),

        # Add indexes for AnswerEvaluation model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_answerevaluation_evaluation_status ON evaluation_answerevaluation(evaluation_status);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_answerevaluation_evaluation_status;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_answerevaluation_is_correct ON evaluation_answerevaluation(is_correct);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_answerevaluation_is_correct;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_answerevaluation_points_awarded ON evaluation_answerevaluation(points_awarded);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_answerevaluation_points_awarded;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_answerevaluation_auto_graded_at ON evaluation_answerevaluation(auto_graded_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_answerevaluation_auto_graded_at;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_answerevaluation_manually_graded_at ON evaluation_answerevaluation(manually_graded_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_answerevaluation_manually_graded_at;"
        ),

        # Add indexes for GradingQueue model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_gradingqueue_priority ON evaluation_gradingqueue(priority);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_gradingqueue_priority;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_gradingqueue_status ON evaluation_gradingqueue(status);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_gradingqueue_status;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_gradingqueue_assigned_to ON evaluation_gradingqueue(assigned_to_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_gradingqueue_assigned_to;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_gradingqueue_due_date ON evaluation_gradingqueue(due_date);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_gradingqueue_due_date;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_gradingqueue_priority_status ON evaluation_gradingqueue(priority, status);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_gradingqueue_priority_status;"
        ),

        # Add indexes for EvaluationReport model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_evaluationreport_report_type ON evaluation_evaluationreport(report_type);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_evaluationreport_report_type;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_evaluationreport_format ON evaluation_evaluationreport(format);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_evaluationreport_format;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_evaluationreport_generated_by ON evaluation_evaluationreport(generated_by_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_evaluationreport_generated_by;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_evaluation_evaluationreport_generated_at ON evaluation_evaluationreport(generated_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_evaluation_evaluationreport_generated_at;"
        ),
    ]