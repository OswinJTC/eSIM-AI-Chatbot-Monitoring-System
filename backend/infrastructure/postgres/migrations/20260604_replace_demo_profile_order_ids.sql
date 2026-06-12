-- Replace patterned demo primary keys with stable UUIDv4-style IDs.
-- Safe to rerun: rows are only updated when the old IDs still exist.

BEGIN;

UPDATE esim_profiles
SET id = '11323a6a-207b-42d2-abf0-22e1a8fab41a'
WHERE id = 'aaaa1111-0000-0000-0000-000000000001';

UPDATE esim_profiles
SET id = '2ada5190-f67d-445e-896a-64f1c10ee08e'
WHERE id = 'aaaa1111-0000-0000-0000-000000000002';

UPDATE esim_profiles
SET id = 'e6331ca4-1a78-454a-99ec-bcd963eb7a8e'
WHERE id = 'aaaa1111-0000-0000-0000-000000000003';

UPDATE orders
SET id = 'f15f352a-3783-4975-b778-407790de6e3b'
WHERE id = 'bbbb1111-0000-0000-0000-000000000001';

UPDATE orders
SET id = '6d623b1c-27a0-4476-b0d8-fc0629414c9b'
WHERE id = 'bbbb1111-0000-0000-0000-000000000002';

UPDATE orders
SET id = 'ebbb9118-c57a-4e2f-a153-ee22d78649ba'
WHERE id = 'bbbb1111-0000-0000-0000-000000000003';

COMMIT;
