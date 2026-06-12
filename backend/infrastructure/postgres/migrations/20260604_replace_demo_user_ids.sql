-- Replace early demo IDs like 11111111-... with stable realistic UUIDs.
-- Safe to rerun: rows are only moved when the old IDs still exist.

BEGIN;

CREATE TEMP TABLE user_id_map (
    old_id UUID PRIMARY KEY,
    new_id UUID NOT NULL
) ON COMMIT DROP;

INSERT INTO user_id_map (old_id, new_id) VALUES
    ('11111111-1111-1111-1111-111111111111', '7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a'),
    ('22222222-2222-2222-2222-222222222222', '2d2bfb85-4e45-4c89-9283-599c7e67d9be'),
    ('33333333-3333-3333-3333-333333333333', 'b9703f51-9f67-478e-8d75-3f57f278dc01');

CREATE TEMP TABLE old_user_data AS
SELECT u.*, m.new_id
FROM users u
JOIN user_id_map m ON u.id = m.old_id;

INSERT INTO users (id, email, name, password_hash, role, avatar_storage_key, created_at)
SELECT
    new_id,
    'migrating-' || new_id::TEXT || '@local.invalid',
    name,
    password_hash,
    role,
    avatar_storage_key,
    created_at
FROM old_user_data
ON CONFLICT (id) DO NOTHING;

UPDATE esim_profiles e SET user_id = m.new_id
FROM user_id_map m
WHERE e.user_id = m.old_id;

UPDATE orders o SET user_id = m.new_id
FROM user_id_map m
WHERE o.user_id = m.old_id;

UPDATE conversations c SET user_id = m.new_id
FROM user_id_map m
WHERE c.user_id = m.old_id;

UPDATE support_tickets s SET user_id = m.new_id
FROM user_id_map m
WHERE s.user_id = m.old_id;

UPDATE user_preferences p SET user_id = m.new_id
FROM user_id_map m
WHERE p.user_id = m.old_id;

UPDATE documents d SET uploaded_by = m.new_id
FROM user_id_map m
WHERE d.uploaded_by = m.old_id;

DELETE FROM users u
USING user_id_map m
WHERE u.id = m.old_id;

UPDATE users u
SET
    email = old.email,
    name = old.name,
    password_hash = old.password_hash,
    role = old.role,
    avatar_storage_key = old.avatar_storage_key,
    created_at = old.created_at
FROM old_user_data old
WHERE u.id = old.new_id;

COMMIT;
