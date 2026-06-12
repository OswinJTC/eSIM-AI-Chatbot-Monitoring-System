-- Replace early demo IDs like 11111111-... in trace storage.
-- Run with clickhouse-client --multiquery.

ALTER TABLE ai_observability.ai_chat_events_raw
UPDATE user_id = '7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a'
WHERE user_id = '11111111-1111-1111-1111-111111111111'
SETTINGS mutations_sync = 1;

ALTER TABLE ai_observability.ai_chat_events_raw
UPDATE user_id = '2d2bfb85-4e45-4c89-9283-599c7e67d9be'
WHERE user_id = '22222222-2222-2222-2222-222222222222'
SETTINGS mutations_sync = 1;

ALTER TABLE ai_observability.ai_chat_events_raw
UPDATE user_id = 'b9703f51-9f67-478e-8d75-3f57f278dc01'
WHERE user_id = '33333333-3333-3333-3333-333333333333'
SETTINGS mutations_sync = 1;

ALTER TABLE ai_observability.ai_chat_events_raw
UPDATE payload = replaceAll(
    replaceAll(
        replaceAll(
            payload,
            '11111111-1111-1111-1111-111111111111',
            '7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a'
        ),
        '22222222-2222-2222-2222-222222222222',
        '2d2bfb85-4e45-4c89-9283-599c7e67d9be'
    ),
    '33333333-3333-3333-3333-333333333333',
    'b9703f51-9f67-478e-8d75-3f57f278dc01'
)
WHERE position(payload, '11111111-1111-1111-1111-111111111111') > 0
   OR position(payload, '22222222-2222-2222-2222-222222222222') > 0
   OR position(payload, '33333333-3333-3333-3333-333333333333') > 0
SETTINGS mutations_sync = 1;

ALTER TABLE ai_observability.ai_chat_events_raw
UPDATE user_id = NULL
WHERE user_id = 'u'
SETTINGS mutations_sync = 1;
