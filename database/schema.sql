-- SkillSwap PostgreSQL schema reference.
-- Apply to the existing database, for example:
--   psql -d skill_exchange_db -f database/schema.sql
-- This script creates tables and indexes only. It does not create a database,
-- modify PostgreSQL's data directory, or drop existing objects.

BEGIN;

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    profile_picture VARCHAR(255),
    bio TEXT,
    location VARCHAR(150),
    preferred_language VARCHAR(80),
    department VARCHAR(120),
    year_of_study VARCHAR(50),
    preferred_communication VARCHAR(80),
    skill_level VARCHAR(50),
    rating DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    total_sessions INTEGER NOT NULL DEFAULT 0,
    completed_sessions INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS skills (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    category VARCHAR(80),
    description VARCHAR(500),
    aliases JSON,
    tags JSON,
    related_skill_ids JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_teach_skills (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    proficiency_level VARCHAR(50) NOT NULL DEFAULT 'Intermediate',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_teach_skill UNIQUE (user_id, skill_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email_lower ON users (lower(email));

CREATE TABLE IF NOT EXISTS user_learn_skills (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    proficiency_level VARCHAR(50) NOT NULL DEFAULT 'Beginner',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS matches (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    matched_user_id INTEGER NOT NULL REFERENCES users (id),
    match_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    matched_skills JSON,
    reason TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS exchange_requests (
    id SERIAL PRIMARY KEY,
    sender_id INTEGER NOT NULL REFERENCES users (id),
    receiver_id INTEGER NOT NULL REFERENCES users (id),
    skill_offered_id INTEGER REFERENCES skills (id),
    skill_requested_id INTEGER REFERENCES skills (id),
    message TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_active_exchange_pair
ON exchange_requests (sender_id, receiver_id, skill_offered_id, skill_requested_id)
WHERE status IN ('pending', 'accepted');

CREATE TABLE IF NOT EXISTS sessions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    partner_user_id INTEGER NOT NULL REFERENCES users (id),
    exchange_request_id INTEGER REFERENCES exchange_requests (id),
    skill_offered_id INTEGER REFERENCES skills (id),
    skill_requested_id INTEGER REFERENCES skills (id),
    session_date DATE,
    start_time TIME WITHOUT TIME ZONE,
    end_time TIME WITHOUT TIME ZONE,
    meeting_link TEXT,
    notes TEXT,
    topic VARCHAR(200),
    exchange_mode VARCHAR(20),
    location TEXT,
    starts_at_utc TIMESTAMP WITH TIME ZONE,
    completion_confirmed_by_user BOOLEAN NOT NULL DEFAULT FALSE,
    completion_confirmed_by_partner BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS skill_acquisitions (
    id SERIAL PRIMARY KEY,
    exchange_request_id INTEGER NOT NULL REFERENCES exchange_requests (id),
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    proficiency_level VARCHAR(50) NOT NULL DEFAULT 'Beginner',
    was_already_teaching BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_skill_acquisition_exchange_user_skill UNIQUE (exchange_request_id, user_id, skill_id)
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
    CONSTRAINT uq_session_reminder_recipient_type UNIQUE (session_id, user_id, reminder_type)
);

CREATE INDEX IF NOT EXISTS ix_session_reminders_status_due ON session_reminders (status, next_attempt_at);

CREATE TABLE IF NOT EXISTS assessments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    session_id INTEGER REFERENCES sessions (id),
    before_score INTEGER NOT NULL DEFAULT 0,
    after_score INTEGER NOT NULL DEFAULT 0,
    improvement_percentage DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    goal_achieved BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_assessment_user_session UNIQUE (user_id, session_id)
);

CREATE TABLE IF NOT EXISTS reviews (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    reviewed_user_id INTEGER NOT NULL REFERENCES users (id),
    session_id INTEGER REFERENCES sessions (id),
    communication DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    teaching_quality DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    helpfulness DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    overall_experience DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    rating DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    feedback TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_review_user_session UNIQUE (user_id, session_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id SERIAL PRIMARY KEY,
    sender_id INTEGER NOT NULL REFERENCES users (id),
    receiver_id INTEGER NOT NULL REFERENCES users (id),
    content TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notifications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    message TEXT NOT NULL,
    notification_type VARCHAR(80) NOT NULL DEFAULT 'info',
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS availability (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    day_of_week VARCHAR(20) NOT NULL,
    start_time TIME WITHOUT TIME ZONE NOT NULL,
    end_time TIME WITHOUT TIME ZONE NOT NULL,
    timezone VARCHAR(80),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learning_progress (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER REFERENCES skills (id),
    before_score INTEGER NOT NULL DEFAULT 0,
    after_score INTEGER NOT NULL DEFAULT 0,
    improvement_percentage DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    goal_achieved BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learning_goals (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    current_proficiency VARCHAR(50) NOT NULL,
    target_proficiency VARCHAR(50) NOT NULL,
    target_date DATE NOT NULL,
    description TEXT,
    milestones JSON,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learning_modes (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    mode VARCHAR(20) NOT NULL,
    current_proficiency VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_learning_mode_user_skill_mode UNIQUE (user_id, skill_id, mode)
);

CREATE TABLE IF NOT EXISTS learning_groups (
    id SERIAL PRIMARY KEY,
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    creator_id INTEGER NOT NULL REFERENCES users (id),
    name VARCHAR(160) NOT NULL,
    description TEXT,
    level VARCHAR(50) NOT NULL DEFAULT 'All levels',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learning_group_members (
    id SERIAL PRIMARY KEY,
    group_id INTEGER NOT NULL REFERENCES learning_groups (id),
    user_id INTEGER NOT NULL REFERENCES users (id),
    current_progress INTEGER NOT NULL DEFAULT 0,
    joined_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_learning_group_member UNIQUE (group_id, user_id)
);

CREATE TABLE IF NOT EXISTS learning_group_posts (
    id SERIAL PRIMARY KEY,
    group_id INTEGER NOT NULL REFERENCES learning_groups (id),
    user_id INTEGER NOT NULL REFERENCES users (id),
    post_type VARCHAR(20) NOT NULL DEFAULT 'experience',
    title VARCHAR(180) NOT NULL,
    content TEXT NOT NULL,
    resource_url VARCHAR(2048),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learning_group_post_reactions (
    id SERIAL PRIMARY KEY,
    post_id INTEGER NOT NULL REFERENCES learning_group_posts (id),
    user_id INTEGER NOT NULL REFERENCES users (id),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_group_post_reaction UNIQUE (post_id, user_id)
);

CREATE TABLE IF NOT EXISTS learning_group_sessions (
    id SERIAL PRIMARY KEY,
    group_id INTEGER NOT NULL REFERENCES learning_groups (id),
    host_id INTEGER NOT NULL REFERENCES users (id),
    title VARCHAR(180) NOT NULL,
    description TEXT,
    session_date DATE NOT NULL,
    start_time TIME WITHOUT TIME ZONE NOT NULL,
    end_time TIME WITHOUT TIME ZONE NOT NULL,
    meeting_link TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learning_group_session_attendance (
    id SERIAL PRIMARY KEY,
    group_session_id INTEGER NOT NULL REFERENCES learning_group_sessions (id),
    user_id INTEGER NOT NULL REFERENCES users (id),
    attended BOOLEAN NOT NULL DEFAULT FALSE,
    registered BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT uq_group_session_attendee UNIQUE (group_session_id, user_id)
);

CREATE TABLE IF NOT EXISTS course_xp (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    activity_type VARCHAR(40) NOT NULL,
    points INTEGER NOT NULL,
    reference_id INTEGER,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_course_xp_activity UNIQUE (user_id, skill_id, activity_type, reference_id)
);

CREATE TABLE IF NOT EXISTS user_badges (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    badge_code VARCHAR(60) NOT NULL,
    badge_name VARCHAR(100) NOT NULL,
    awarded_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_badge UNIQUE (user_id, badge_code)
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

CREATE TABLE IF NOT EXISTS user_blocks (
    id SERIAL PRIMARY KEY,
    blocker_id INTEGER NOT NULL REFERENCES users (id),
    blocked_id INTEGER NOT NULL REFERENCES users (id),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_block UNIQUE (blocker_id, blocked_id)
);

CREATE TABLE IF NOT EXISTS user_reports (
    id SERIAL PRIMARY KEY,
    reporter_id INTEGER NOT NULL REFERENCES users (id),
    reported_user_id INTEGER NOT NULL REFERENCES users (id),
    reason VARCHAR(80) NOT NULL,
    details TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'open',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS skill_suggestions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    name VARCHAR(150) NOT NULL,
    category VARCHAR(80),
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS individual_learning_requests (
    id SERIAL PRIMARY KEY,
    learner_id INTEGER NOT NULL REFERENCES users (id),
    teacher_id INTEGER NOT NULL REFERENCES users (id),
    skill_id INTEGER NOT NULL REFERENCES skills (id),
    message TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    session_date DATE,
    start_time TIME WITHOUT TIME ZONE,
    end_time TIME WITHOUT TIME ZONE,
    meeting_link TEXT,
    session_id INTEGER REFERENCES sessions (id),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Upgrade databases created from earlier versions of this reference schema.
ALTER TABLE IF EXISTS sessions ALTER COLUMN meeting_link TYPE TEXT;

CREATE INDEX IF NOT EXISTS ix_users_id ON users (id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_skills_id ON skills (id);
CREATE UNIQUE INDEX IF NOT EXISTS ix_skills_name ON skills (name);
CREATE INDEX IF NOT EXISTS ix_user_teach_skills_id ON user_teach_skills (id);
CREATE INDEX IF NOT EXISTS ix_user_teach_skills_user_id ON user_teach_skills (user_id);
CREATE INDEX IF NOT EXISTS ix_user_teach_skills_skill_id ON user_teach_skills (skill_id);
CREATE INDEX IF NOT EXISTS ix_user_learn_skills_id ON user_learn_skills (id);
CREATE INDEX IF NOT EXISTS ix_user_learn_skills_user_id ON user_learn_skills (user_id);
CREATE INDEX IF NOT EXISTS ix_user_learn_skills_skill_id ON user_learn_skills (skill_id);
CREATE INDEX IF NOT EXISTS ix_matches_id ON matches (id);
CREATE INDEX IF NOT EXISTS ix_matches_user_id ON matches (user_id);
CREATE INDEX IF NOT EXISTS ix_matches_matched_user_id ON matches (matched_user_id);
CREATE INDEX IF NOT EXISTS ix_exchange_requests_id ON exchange_requests (id);
CREATE INDEX IF NOT EXISTS ix_exchange_requests_sender_id ON exchange_requests (sender_id);
CREATE INDEX IF NOT EXISTS ix_exchange_requests_receiver_id ON exchange_requests (receiver_id);
CREATE INDEX IF NOT EXISTS ix_sessions_id ON sessions (id);
CREATE INDEX IF NOT EXISTS ix_sessions_user_id ON sessions (user_id);
CREATE INDEX IF NOT EXISTS ix_sessions_partner_user_id ON sessions (partner_user_id);
CREATE INDEX IF NOT EXISTS ix_assessments_id ON assessments (id);
CREATE INDEX IF NOT EXISTS ix_assessments_user_id ON assessments (user_id);
CREATE INDEX IF NOT EXISTS ix_assessments_session_id ON assessments (session_id);
CREATE INDEX IF NOT EXISTS ix_reviews_id ON reviews (id);
CREATE INDEX IF NOT EXISTS ix_reviews_user_id ON reviews (user_id);
CREATE INDEX IF NOT EXISTS ix_reviews_reviewed_user_id ON reviews (reviewed_user_id);
CREATE INDEX IF NOT EXISTS ix_reviews_session_id ON reviews (session_id);
CREATE INDEX IF NOT EXISTS ix_messages_id ON messages (id);
CREATE INDEX IF NOT EXISTS ix_messages_sender_id ON messages (sender_id);
CREATE INDEX IF NOT EXISTS ix_messages_receiver_id ON messages (receiver_id);
CREATE INDEX IF NOT EXISTS ix_notifications_id ON notifications (id);
CREATE INDEX IF NOT EXISTS ix_notifications_user_id ON notifications (user_id);
CREATE INDEX IF NOT EXISTS ix_availability_id ON availability (id);
CREATE INDEX IF NOT EXISTS ix_availability_user_id ON availability (user_id);
CREATE INDEX IF NOT EXISTS ix_learning_progress_id ON learning_progress (id);
CREATE INDEX IF NOT EXISTS ix_learning_progress_user_id ON learning_progress (user_id);
CREATE INDEX IF NOT EXISTS ix_learning_progress_skill_id ON learning_progress (skill_id);
CREATE INDEX IF NOT EXISTS ix_learning_goals_id ON learning_goals (id);
CREATE INDEX IF NOT EXISTS ix_learning_goals_user_id ON learning_goals (user_id);
CREATE INDEX IF NOT EXISTS ix_learning_goals_skill_id ON learning_goals (skill_id);
CREATE INDEX IF NOT EXISTS ix_learning_modes_id ON learning_modes (id);
CREATE INDEX IF NOT EXISTS ix_learning_modes_user_id ON learning_modes (user_id);
CREATE INDEX IF NOT EXISTS ix_learning_modes_skill_id ON learning_modes (skill_id);
CREATE INDEX IF NOT EXISTS ix_learning_groups_id ON learning_groups (id);
CREATE INDEX IF NOT EXISTS ix_learning_groups_skill_id ON learning_groups (skill_id);
CREATE INDEX IF NOT EXISTS ix_learning_groups_creator_id ON learning_groups (creator_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_members_id ON learning_group_members (id);
CREATE INDEX IF NOT EXISTS ix_learning_group_members_group_id ON learning_group_members (group_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_members_user_id ON learning_group_members (user_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_posts_id ON learning_group_posts (id);
CREATE INDEX IF NOT EXISTS ix_learning_group_posts_group_id ON learning_group_posts (group_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_posts_user_id ON learning_group_posts (user_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_post_reactions_id ON learning_group_post_reactions (id);
CREATE INDEX IF NOT EXISTS ix_learning_group_post_reactions_post_id ON learning_group_post_reactions (post_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_post_reactions_user_id ON learning_group_post_reactions (user_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_sessions_id ON learning_group_sessions (id);
CREATE INDEX IF NOT EXISTS ix_learning_group_sessions_group_id ON learning_group_sessions (group_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_sessions_host_id ON learning_group_sessions (host_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_session_attendance_id ON learning_group_session_attendance (id);
CREATE INDEX IF NOT EXISTS ix_learning_group_session_attendance_group_session_id ON learning_group_session_attendance (group_session_id);
CREATE INDEX IF NOT EXISTS ix_learning_group_session_attendance_user_id ON learning_group_session_attendance (user_id);
CREATE INDEX IF NOT EXISTS ix_course_xp_id ON course_xp (id);
CREATE INDEX IF NOT EXISTS ix_course_xp_user_id ON course_xp (user_id);
CREATE INDEX IF NOT EXISTS ix_course_xp_skill_id ON course_xp (skill_id);
CREATE INDEX IF NOT EXISTS ix_user_badges_id ON user_badges (id);
CREATE INDEX IF NOT EXISTS ix_user_badges_user_id ON user_badges (user_id);
CREATE INDEX IF NOT EXISTS ix_user_blocks_id ON user_blocks (id);
CREATE INDEX IF NOT EXISTS ix_user_blocks_blocker_id ON user_blocks (blocker_id);
CREATE INDEX IF NOT EXISTS ix_user_blocks_blocked_id ON user_blocks (blocked_id);
CREATE INDEX IF NOT EXISTS ix_user_reports_id ON user_reports (id);
CREATE INDEX IF NOT EXISTS ix_user_reports_reporter_id ON user_reports (reporter_id);
CREATE INDEX IF NOT EXISTS ix_user_reports_reported_user_id ON user_reports (reported_user_id);
CREATE INDEX IF NOT EXISTS ix_individual_learning_requests_id ON individual_learning_requests (id);
CREATE INDEX IF NOT EXISTS ix_individual_learning_requests_learner_id ON individual_learning_requests (learner_id);
CREATE INDEX IF NOT EXISTS ix_individual_learning_requests_teacher_id ON individual_learning_requests (teacher_id);
CREATE INDEX IF NOT EXISTS ix_individual_learning_requests_skill_id ON individual_learning_requests (skill_id);

COMMIT;