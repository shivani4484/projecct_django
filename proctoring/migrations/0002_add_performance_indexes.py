"""
Add database indexes for performance optimization.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('proctoring', '0001_initial'),
    ]

    operations = [
        # Add indexes for ProctoringSession model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_session_status ON proctoring_session(status);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_session_status;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_session_started_at ON proctoring_session(started_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_session_started_at;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_session_last_heartbeat ON proctoring_session(last_heartbeat);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_session_last_heartbeat;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_session_incidents_count ON proctoring_session(incidents_count);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_session_incidents_count;"
        ),

        # Add indexes for ProctoringIncident model (some already exist in model)
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_incident_auto_detected ON proctoring_incident(auto_detected);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_incident_auto_detected;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_incident_confidence_score ON proctoring_incident(confidence_score);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_incident_confidence_score;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_incident_reviewed_at ON proctoring_incident(reviewed_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_incident_reviewed_at;"
        ),

        # Add indexes for ProctoringAlert model (some already exist in model)
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_alert_acknowledged_at ON proctoring_alert(acknowledged_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_alert_acknowledged_at;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_proctoring_alert_resolved_at ON proctoring_alert(resolved_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_proctoring_alert_resolved_at;"
        ),
    ]