-- Add a richer eSIM marketplace catalog.
-- Safe to rerun.

INSERT INTO esim_products
  (id, country, plan_name, data_limit_mb, duration_days, price, currency, is_active) VALUES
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
