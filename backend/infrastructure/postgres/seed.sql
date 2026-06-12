-- Seed users. Passwords below are bcrypt hashes generated against:
--   demo@esim.test     / demo1234
--   admin@esim.test    / admin1234
--   alice@esim.test    / alice1234
-- See README "Quick start" for how to log in.

INSERT INTO users (id, email, name, password_hash, role) VALUES
  ('7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a',
   'demo@esim.test',  'Demo User',
   '$2b$10$qltWkrwHYoAZYDgzCfhBKeXskfPuHxodzQkWgjKA82eD2ZmvkIsku', 'user'),
  ('2d2bfb85-4e45-4c89-9283-599c7e67d9be',
   'admin@esim.test', 'Admin User',
   '$2b$10$8v7OSPAAIhHmnh.tqFj.NebCDrJaZN6UdAoskIFtdnENoFfOwkiOS', 'admin'),
  ('b9703f51-9f67-478e-8d75-3f57f278dc01',
   'alice@esim.test', 'Alice Wong',
   '$2b$10$59gjQ6IVelDQ5rVdZLWDZOy05SsjcSK4n1tlz26//6qNWGNfl5Kwq', 'user')
ON CONFLICT (email) DO NOTHING;

-- eSIM profiles
INSERT INTO esim_profiles
  (id, user_id, iccid, country, plan_name, data_limit_mb, data_used_mb, activation_status, expired_at) VALUES
  ('90db5d4b-2eb1-4a83-b1c7-c44c83d63543',
   '7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a',
   '8901260000000000001', 'Japan', '7-day 5GB', 5000, 1820, 'active', NOW() + INTERVAL '4 days'),
  ('3c5c3b66-f38b-4654-b65f-7d126151dd2d',
   '7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a',
   '8901260000000000002', 'Singapore', '3-day 2GB', 2000, 2000, 'expired', NOW() - INTERVAL '12 days'),
  ('93e4b22f-5353-491c-891e-efc1eeff1a68',
   'b9703f51-9f67-478e-8d75-3f57f278dc01',
   '8901260000000000010', 'Thailand', '15-day 10GB', 10000, 350, 'active', NOW() + INTERVAL '14 days')
ON CONFLICT (iccid) DO NOTHING;

-- Orders
INSERT INTO orders (id, user_id, plan_name, price, currency, payment_status, created_at) VALUES
  ('95d140c7-6468-4547-9371-f1a1618d15ca',
   '7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a', '7-day 5GB Japan',  19.90, 'USD', 'paid', NOW() - INTERVAL '3 days'),
  ('ef1f2bc7-5cb1-4242-bb93-ffbe62de2d38',
   '7f2b5f32-8b7f-4f93-9f6e-4e0c9bb2b41a', '3-day 2GB Singapore',  9.90, 'USD', 'paid', NOW() - INTERVAL '15 days'),
  ('22375cfa-d009-4e12-8e1f-8c1392c56bd8',
   'b9703f51-9f67-478e-8d75-3f57f278dc01', '15-day 10GB Thailand', 29.90, 'USD', 'paid', NOW() - INTERVAL '1 day')
ON CONFLICT (id) DO NOTHING;

-- Product catalog
INSERT INTO esim_products
  (id, country, plan_name, data_limit_mb, duration_days, price, currency, is_active) VALUES
  ('3e825cb3-19a0-4e30-a569-305f02c856d7', 'Japan', '7-day 5GB', 5000, 7, 19.90, 'USD', TRUE),
  ('69ae04b9-951d-4323-89c2-8f557fa9dbea', 'Singapore', '3-day 2GB', 2000, 3, 9.90, 'USD', TRUE),
  ('702c1cf0-30e6-45a5-965b-195c7b26fe1f', 'Thailand', '15-day 10GB', 10000, 15, 29.90, 'USD', TRUE),
  ('7ef101bb-d17f-4fe3-9742-3f4b62c938e7', 'Japan', '30-day 20GB', 20000, 30, 49.90, 'USD', TRUE),
  ('f3b1ef34-15f2-4a43-81d1-a4fa9caec91a', 'Taiwan', '5-day 3GB', 3000, 5, 11.90, 'USD', TRUE),
  ('1bd0a66d-4136-49fd-b02b-d2de6828b9be', 'Taiwan', '15-day 10GB', 10000, 15, 24.90, 'USD', TRUE),
  ('5fdd66a7-5906-4696-b513-809063ad97be', 'South Korea', '7-day 5GB', 5000, 7, 17.90, 'USD', TRUE),
  ('66f7f268-458e-4c4d-bcf7-02719055fc2f', 'South Korea', '30-day 15GB', 15000, 30, 39.90, 'USD', TRUE),
  ('8df9519a-c69a-485f-8a0e-c53fe866c56c', 'United States', '10-day 10GB', 10000, 10, 34.90, 'USD', TRUE),
  ('d7e285d4-f377-4961-acf9-778821307390', 'Europe', '14-day 12GB', 12000, 14, 36.90, 'USD', TRUE),
  ('ad653214-9dcc-4e4e-8b3c-e26877f3279e', 'Europe', '30-day 30GB', 30000, 30, 69.90, 'USD', TRUE),
  ('df5e7e9e-efb6-4448-8068-5d76803fdd5f', 'Global', '30-day 50GB', 50000, 30, 99.90, 'USD', TRUE)
ON CONFLICT (id) DO NOTHING;
