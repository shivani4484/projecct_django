"""
Add database indexes for performance optimization.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('exams', '0001_initial'),
    ]

    operations = [
        # Add indexes for Exam model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_exam_status ON exams_exam(status);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_exam_status;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_exam_start_time ON exams_exam(start_time);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_exam_start_time;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_exam_end_time ON exams_exam(end_time);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_exam_end_time;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_exam_created_by ON exams_exam(created_by_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_exam_created_by;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_exam_status_time ON exams_exam(status, start_time, end_time);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_exam_status_time;"
        ),

        # Add indexes for Question model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_question_exam_order ON exams_question(exam_id, \"order\");",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_question_exam_order;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_question_type ON exams_question(question_type);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_question_type;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_question_is_active ON exams_question(is_active);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_question_is_active;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_question_exam_active ON exams_question(exam_id, is_active);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_question_exam_active;"
        ),

        # Add indexes for ExamSession model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_examsession_candidate ON exams_examsession(candidate_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_examsession_candidate;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_examsession_exam ON exams_examsession(exam_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_examsession_exam;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_examsession_status ON exams_examsession(status);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_examsession_status;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_examsession_start_time ON exams_examsession(start_time);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_examsession_start_time;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_examsession_ip_address ON exams_examsession(ip_address);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_examsession_ip_address;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_examsession_exam_status ON exams_examsession(exam_id, status);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_examsession_exam_status;"
        ),

        # Add indexes for Answer model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_answer_session ON exams_answer(session_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_answer_session;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_answer_question ON exams_answer(question_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_answer_question;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_answer_submitted_at ON exams_answer(submitted_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_answer_submitted_at;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_answer_is_flagged ON exams_answer(is_flagged);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_answer_is_flagged;"
        ),

        # Add indexes for MCQOption model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_mcqoption_mcq_question ON exams_mcqoption(mcq_question_id);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_mcqoption_mcq_question;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_exams_mcqoption_is_correct ON exams_mcqoption(is_correct);",
            reverse_sql="DROP INDEX IF EXISTS idx_exams_mcqoption_is_correct;"
        ),
    ]