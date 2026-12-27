-- Additive migration for SkillSwap enhancements.
-- Safe to run on an existing PostgreSQL database. It does not drop or rewrite data.

BEGIN;

ALTER TABLE skills ADD COLUMN IF NOT EXISTS aliases JSON;
ALTER TABLE skills ADD COLUMN IF NOT EXISTS tags JSON;
ALTER TABLE skills ADD COLUMN IF NOT EXISTS related_skill_ids JSON;
ALTER TABLE learning_goals ADD COLUMN IF NOT EXISTS milestones JSON;
ALTER TABLE learning_group_sessions ADD COLUMN IF NOT EXISTS description TEXT;
ALTER TABLE learning_group_session_attendance ADD COLUMN IF NOT EXISTS registered BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS department VARCHAR(120);
ALTER TABLE users ADD COLUMN IF NOT EXISTS year_of_study VARCHAR(50);
ALTER TABLE users ADD COLUMN IF NOT EXISTS preferred_communication VARCHAR(80);
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS topic VARCHAR(200);
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS exchange_mode VARCHAR(20);
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS location TEXT;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS exchange_request_id INTEGER REFERENCES exchange_requests (id);
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS starts_at_utc TIMESTAMP WITH TIME ZONE;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS completion_confirmed_by_user BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS completion_confirmed_by_partner BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE sessions
SET starts_at_utc = ((session_date + start_time) AT TIME ZONE 'Asia/Kolkata')
WHERE starts_at_utc IS NULL
  AND session_date IS NOT NULL
  AND start_time IS NOT NULL;

CREATE TABLE IF NOT EXISTS skill_acquisitions (
    id SERIAL PRIMARY KEY,
    exchange_request_id INTEGER NOT NULL REFERENCES exchange_requests (id),
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    proficiency_level VARCHAR(50) NOT NULL DEFAULT 'Beginner',
    was_already_teaching BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_skill_acquisition_exchange_user_skill
        UNIQUE (exchange_request_id, user_id, skill_id)
);

CREATE TABLE IF NOT EXISTS session_reminders (
    id SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions (id),
    user_id INTEGER NOT NULL REFERENCES users (id),
    reminder_type VARCHAR(40) NOT NULL DEFAULT 'one_hour',
    scheduled_at_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMP WITH TIME ZONE,
    lease_until TIMESTAMP WITH TIME ZONE,
    sent_at TIMESTAMP WITH TIME ZONE,
    last_error_code VARCHAR(80),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_session_reminder_recipient_type
        UNIQUE (session_id, user_id, reminder_type)
);

CREATE INDEX IF NOT EXISTS ix_session_reminders_status_due
    ON session_reminders (status, next_attempt_at);

DO $$
BEGIN
    IF EXISTS (
        SELECT lower(email)
        FROM users
        GROUP BY lower(email)
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION
            'Cannot create uq_users_email_lower: duplicate case-insensitive user emails exist. Resolve them before applying this migration.';
    END IF;
    CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower ON users (lower(email));
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_indexes
        WHERE schemaname = current_schema()
          AND indexname = 'uq_user_teach_skill'
    ) AND NOT EXISTS (
        SELECT 1 FROM user_teach_skills
        GROUP BY user_id, skill_id
        HAVING COUNT(*) > 1
    ) THEN
        CREATE UNIQUE INDEX uq_user_teach_skill ON user_teach_skills (user_id, skill_id);
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS skill_suggestions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    name VARCHAR(150) NOT NULL,
    category VARCHAR(80),
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS badge_definitions (
    id SERIAL PRIMARY KEY,
    code VARCHAR(60) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    icon VARCHAR(80),
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS learning_resources (
    id SERIAL PRIMARY KEY,
    creator_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER REFERENCES skills (id),
    group_id INTEGER REFERENCES learning_groups (id),
    title VARCHAR(180) NOT NULL,
    description TEXT,
    resource_type VARCHAR(30) NOT NULL,
    url VARCHAR(2048) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_learning_resources_creator_id ON learning_resources (creator_id);
CREATE INDEX IF NOT EXISTS ix_learning_resources_skill_id ON learning_resources (skill_id);
CREATE INDEX IF NOT EXISTS ix_learning_resources_group_id ON learning_resources (group_id);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_indexes
        WHERE schemaname = current_schema()
          AND indexname = 'uq_active_exchange_pair'
    ) AND NOT EXISTS (
        SELECT 1 FROM exchange_requests
        WHERE status IN ('pending', 'accepted')
        GROUP BY sender_id, receiver_id, skill_offered_id, skill_requested_id
        HAVING COUNT(*) > 1
    ) THEN
        CREATE UNIQUE INDEX uq_active_exchange_pair
        ON exchange_requests (sender_id, receiver_id, skill_offered_id, skill_requested_id)
        WHERE status IN ('pending', 'accepted');
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_assessment_user_session'
    ) AND NOT EXISTS (
        SELECT 1 FROM assessments WHERE session_id IS NOT NULL
        GROUP BY user_id, session_id HAVING COUNT(*) > 1
    ) THEN
        ALTER TABLE assessments
            ADD CONSTRAINT uq_assessment_user_session UNIQUE (user_id, session_id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_course_xp_activity'
    ) AND NOT EXISTS (
        SELECT 1 FROM course_xp
        WHERE reference_id IS NOT NULL
        GROUP BY user_id, skill_id, activity_type, reference_id HAVING COUNT(*) > 1
    ) THEN
        ALTER TABLE course_xp
            ADD CONSTRAINT uq_course_xp_activity UNIQUE (user_id, skill_id, activity_type, reference_id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_review_user_session'
    ) AND NOT EXISTS (
        SELECT 1 FROM reviews WHERE session_id IS NOT NULL
        GROUP BY user_id, session_id HAVING COUNT(*) > 1
    ) THEN
        ALTER TABLE reviews
            ADD CONSTRAINT uq_review_user_session UNIQUE (user_id, session_id);
    END IF;
END $$;

COMMIT;
