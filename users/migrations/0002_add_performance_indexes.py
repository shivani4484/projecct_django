"""
Add database indexes for performance optimization.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        # Add indexes for CustomUser model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_customuser_role ON users_customuser(role);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_customuser_role;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_customuser_is_verified ON users_customuser(is_verified);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_customuser_is_verified;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_customuser_created_at ON users_customuser(created_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_customuser_created_at;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_customuser_role_verified ON users_customuser(role, is_verified);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_customuser_role_verified;"
        ),

        # Add indexes for OTPVerification model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_otpverification_user_purpose ON users_otpverification(user_id, purpose);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_otpverification_user_purpose;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_otpverification_expires_at ON users_otpverification(expires_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_otpverification_expires_at;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_otpverification_is_used ON users_otpverification(is_used);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_otpverification_is_used;"
        ),

        # Add indexes for IdentityVerification model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_identityverification_status ON users_identityverification(status);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_identityverification_status;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_identityverification_verified_at ON users_identityverification(verified_at);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_identityverification_verified_at;"
        ),

        # Add indexes for LocationVerification model
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_locationverification_ip_address ON users_locationverification(ip_address);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_locationverification_ip_address;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_locationverification_status ON users_locationverification(status);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_locationverification_status;"
        ),
        migrations.RunSQL(
            "CREATE INDEX IF NOT EXISTS idx_users_locationverification_country_code ON users_locationverification(country_code);",
            reverse_sql="DROP INDEX IF EXISTS idx_users_locationverification_country_code;"
        ),
    ]