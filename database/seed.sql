-- Starter skill catalog used by the SkillSwap API.
-- Apply after schema.sql, for example:
--   psql -d skill_exchange_db -f database/seed.sql
-- Safe to re-run: existing catalog rows are updated by unique skill name.

BEGIN;

INSERT INTO skills (name, category) VALUES
    ('Python', 'Technology'),
    ('JavaScript', 'Technology'),
    ('Web design', 'Design'),
    ('Data analysis', 'Technology'),
    ('Photography', 'Creative'),
    ('Graphic design', 'Design'),
    ('Spanish', 'Language'),
    ('French', 'Language'),
    ('Public speaking', 'Communication'),
    ('Writing', 'Communication'),
    ('Guitar', 'Music'),
    ('Piano', 'Music'),
    ('Cooking', 'Lifestyle'),
    ('Digital marketing', 'Business'),
    ('Video editing', 'Creative'),
    ('Data Science', 'Technology'),
    ('Machine Learning', 'Technology'),
    ('Artificial Intelligence', 'Technology'),
    ('Figma', 'Design'),
    ('HTML/CSS', 'Technology'),
    ('Web Development', 'Technology'),
    ('Content Creation', 'Creative'),
    ('Photoshop', 'Creative')
ON CONFLICT (name) DO UPDATE
SET category = EXCLUDED.category;

UPDATE skills SET aliases = '["Data Science"]', tags = '["python","data"]', related_skill_ids = NULL WHERE name = 'Python';
UPDATE skills SET aliases = '["Figma","UI Design","User Interface"]', tags = '["design","ui"]', related_skill_ids = NULL WHERE name = 'Web design';
UPDATE skills SET aliases = '["Content Creation"]', tags = '["video","editing","content"]', related_skill_ids = NULL WHERE name = 'Video editing';
UPDATE skills SET aliases = '["Analytics","Data Analysis"]', tags = '["data","python","statistics"]' WHERE name = 'Data Science';
UPDATE skills SET aliases = '["ML"]', tags = '["ai","models","data"]' WHERE name = 'Machine Learning';
UPDATE skills SET aliases = '["AI"]', tags = '["machine learning","automation","models"]' WHERE name = 'Artificial Intelligence';
UPDATE skills SET aliases = '["UI Design","User Interface"]', tags = '["design","prototype","wireframe"]' WHERE name = 'Figma';
UPDATE skills SET aliases = '["HTML","CSS","Frontend"]', tags = '["web","markup","styles"]' WHERE name = 'HTML/CSS';
UPDATE skills SET aliases = '["Web Development","Frontend Development"]', tags = '["web","html","css","javascript"]' WHERE name = 'Web Development';
UPDATE skills SET aliases = '["Video Editing","Social Media Content"]', tags = '["video","editing","storytelling"]' WHERE name = 'Content Creation';

UPDATE skills AS source SET related_skill_ids =
  (SELECT json_agg(target.id) FROM skills target WHERE target.name = ANY(ARRAY['Data Science','Data analysis']))
WHERE source.name = 'Python';
UPDATE skills AS source SET related_skill_ids =
  (SELECT json_agg(target.id) FROM skills target WHERE target.name = ANY(ARRAY['Artificial Intelligence','Data Science']))
WHERE source.name = 'Machine Learning';
UPDATE skills AS source SET related_skill_ids =
  (SELECT json_agg(target.id) FROM skills target WHERE target.name = ANY(ARRAY['Machine Learning']))
WHERE source.name = 'Artificial Intelligence';
UPDATE skills AS source SET related_skill_ids =
  (SELECT json_agg(target.id) FROM skills target WHERE target.name = ANY(ARRAY['UI Design','Graphic design','Web design']))
WHERE source.name = 'Figma';
UPDATE skills AS source SET related_skill_ids =
  (SELECT json_agg(target.id) FROM skills target WHERE target.name = ANY(ARRAY['HTML/CSS','JavaScript']))
WHERE source.name = 'Web Development';
UPDATE skills AS source SET related_skill_ids =
  (SELECT json_agg(target.id) FROM skills target WHERE target.name = ANY(ARRAY['Video editing','Content Creation']))
WHERE source.name = 'Content Creation';
UPDATE skills SET aliases = '["Adobe Photoshop","Photo Editing","Image Editing"]', tags = '["design","photo","graphics"]' WHERE name = 'Photoshop';
UPDATE skills AS source SET related_skill_ids =
  (SELECT json_agg(target.id) FROM skills target WHERE target.name = ANY(ARRAY['Graphic design','Figma','Photography']))
WHERE source.name = 'Photoshop';

INSERT INTO badge_definitions (code, name, description, is_active) VALUES
 ('first_group_session','First Group Session','Participate in a group learning session', TRUE),
 ('first_teaching_session','First Teaching Session','Complete a first successful teaching session', TRUE),
 ('helpful_peer','Helpful Peer','Share helpful tips or solutions', TRUE),
 ('five_sessions','5 Sessions Completed','Complete five learning sessions', TRUE),
 ('ten_sessions','10 Sessions Completed','Complete ten learning sessions', TRUE),
 ('seven_day_streak','7-Day Learning Streak','Learn on seven distinct days', TRUE),
 ('course_finisher','Course Finisher','Complete a learning goal', TRUE),
 ('assessment_improver','Assessment Improver','Improve an assessment score', TRUE),
 ('top_peer_teacher','Top Peer Teacher','Receive consistently strong peer feedback', TRUE)
ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, description = EXCLUDED.description, is_active = EXCLUDED.is_active;
 

COMMIT;