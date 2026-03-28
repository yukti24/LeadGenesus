-- =============================================================
-- Seed: Subscription Plans
-- =============================================================
USE leadgenesus;

INSERT INTO plans (name, slug, price_monthly, credits_per_month, max_leads_per_job, description) VALUES
(
    'Starter',
    'starter',
    29.00,
    500,
    500,
    'Perfect for small sales teams getting started with AI-powered lead generation.'
),
(
    'Pro',
    'pro',
    79.00,
    2000,
    1000,
    'For growing teams that need higher volume and richer lead enrichment.'
),
(
    'Enterprise',
    'enterprise',
    199.00,
    10000,
    1000,
    'Unlimited scale for large sales organizations with advanced enrichment needs.'
);
