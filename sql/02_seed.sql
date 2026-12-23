-- 02_seed.sql
-- Reference dictionaries and the product catalog.
--
-- Catalog prices are estimates produced by
-- notebooks/customers/02_pricing_regression.ipynb (R2 - 0.993, MAE - 1.13 USD).

INSERT INTO core.contract_types (contract_type_id, name) VALUES
    (1, 'Month-to-month'),
    (2, 'One year'),
    (3, 'Two year')
ON CONFLICT (contract_type_id) DO UPDATE SET name = EXCLUDED.name;

INSERT INTO core.payment_methods (payment_method_id, name) VALUES
    (1, 'Electronic check'),
    (2, 'Mailed check'),
    (3, 'Bank transfer (automatic)'),
    (4, 'Credit card (automatic)')
ON CONFLICT (payment_method_id) DO UPDATE SET name = EXCLUDED.name;

INSERT INTO core.product_catalog
    (product_id, name, type, category, price, is_active)
VALUES
    ('PROD_PHONE',             'Phone Service',       'Base',   'Voice',          20.90, TRUE),
    ('PROD_MULTI_LINE',        'Multiple Lines',      'Add-on', 'Voice',           5.27, TRUE),
    ('PROD_INTERNET_DSL',      'Internet DSL',        'Base',   'Internet',       25.62, TRUE),
    ('PROD_INTERNET_CABLE',    'Internet Cable',      'Base',   'Internet',       27.50, TRUE),
    ('PROD_INTERNET_FIBER',    'Internet Fiber',      'Base',   'Internet',       50.02, TRUE),
    ('PROD_ONLINE_SECURITY',   'Online Security',     'Add-on', 'Security',        4.63, TRUE),
    ('PROD_ONLINE_BACKUP',     'Online Backup',       'Add-on', 'Security',        4.89, TRUE),
    ('PROD_DEVICE_PROTECTION', 'Device Protection',   'Add-on', 'Protection',      4.98, TRUE),
    ('PROD_TECH_SUPPORT',      'Premium Tech Support', 'Add-on', 'Support',        4.63, TRUE),
    ('PROD_STREAMING_TV',      'Streaming TV',        'Add-on', 'Entertainment',  10.19, TRUE),
    ('PROD_STREAMING_MOVIES',  'Streaming Movies',    'Add-on', 'Entertainment',  10.46, TRUE),
    ('PROD_STREAMING_MUSIC',   'Streaming Music',     'Add-on', 'Entertainment',   0.00, TRUE)
ON CONFLICT (product_id) DO UPDATE SET
    name      = EXCLUDED.name,
    type      = EXCLUDED.type,
    category  = EXCLUDED.category,
    price     = EXCLUDED.price,
    is_active = EXCLUDED.is_active;
