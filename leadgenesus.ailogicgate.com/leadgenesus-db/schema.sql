-- =============================================================
-- LeadGenesus Database Schema
-- MySQL 9.6.0
-- =============================================================

CREATE DATABASE IF NOT EXISTS leadgenesus CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE leadgenesus;

-- =============================================================
-- 1. USERS
-- =============================================================
CREATE TABLE users (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    email           VARCHAR(255) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    first_name      VARCHAR(100) NOT NULL,
    last_name       VARCHAR(100) NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    is_verified     BOOLEAN NOT NULL DEFAULT FALSE,
    verify_token    VARCHAR(255) NULL,
    reset_token     VARCHAR(255) NULL,
    reset_token_expires_at DATETIME NULL,
    last_login_at   DATETIME NULL,
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_email (email),
    INDEX idx_users_is_active (is_active)
) ENGINE=InnoDB;

-- =============================================================
-- 2. PLANS (Subscription Tiers)
-- =============================================================
CREATE TABLE plans (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name                VARCHAR(100) NOT NULL,           -- Starter, Pro, Enterprise
    slug                VARCHAR(100) NOT NULL UNIQUE,    -- starter, pro, enterprise
    price_monthly       DECIMAL(10, 2) NOT NULL,
    credits_per_month   INT UNSIGNED NOT NULL,
    max_leads_per_job   INT UNSIGNED NOT NULL DEFAULT 1000,
    description         TEXT NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    stripe_price_id     VARCHAR(255) NULL,               -- Stripe price ID for this plan
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_plans_slug (slug),
    INDEX idx_plans_is_active (is_active)
) ENGINE=InnoDB;

-- =============================================================
-- 3. SUBSCRIPTIONS
-- =============================================================
CREATE TABLE subscriptions (
    id                          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id                     BIGINT UNSIGNED NOT NULL,
    plan_id                     BIGINT UNSIGNED NOT NULL,
    status                      ENUM('active', 'cancelled', 'expired', 'past_due', 'trialing') NOT NULL DEFAULT 'active',
    stripe_subscription_id      VARCHAR(255) NULL UNIQUE,
    stripe_customer_id          VARCHAR(255) NULL,
    current_period_start        DATETIME NOT NULL,
    current_period_end          DATETIME NOT NULL,
    cancelled_at                DATETIME NULL,
    created_at                  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at                  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_subscriptions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_subscriptions_plan FOREIGN KEY (plan_id) REFERENCES plans(id),
    INDEX idx_subscriptions_user_id (user_id),
    INDEX idx_subscriptions_status (status),
    INDEX idx_subscriptions_period_end (current_period_end)
) ENGINE=InnoDB;

-- =============================================================
-- 4. CREDIT BALANCES (current balance snapshot per user)
-- =============================================================
CREATE TABLE credit_balances (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id     BIGINT UNSIGNED NOT NULL UNIQUE,
    balance     INT NOT NULL DEFAULT 0,
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_credit_balances_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- =============================================================
-- 5. CREDIT TRANSACTIONS (full ledger)
-- =============================================================
CREATE TABLE credit_transactions (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             BIGINT UNSIGNED NOT NULL,
    amount              INT NOT NULL,                   -- positive = credit, negative = debit
    balance_after       INT NOT NULL,                   -- balance snapshot after this transaction
    transaction_type    ENUM(
                            'subscription_grant',       -- monthly credits granted
                            'job_deduction',            -- credits used for a job
                            'purchase',                 -- one-time credit purchase
                            'refund',                   -- credits refunded
                            'manual_adjustment'         -- admin adjustment
                        ) NOT NULL,
    reference_id        BIGINT UNSIGNED NULL,           -- job_id or payment_id
    reference_type      ENUM('job', 'payment') NULL,
    description         VARCHAR(500) NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_credit_transactions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_credit_transactions_user_id (user_id),
    INDEX idx_credit_transactions_type (transaction_type),
    INDEX idx_credit_transactions_created_at (created_at)
) ENGINE=InnoDB;

-- =============================================================
-- 6. PAYMENTS
-- =============================================================
CREATE TABLE payments (
    id                          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id                     BIGINT UNSIGNED NOT NULL,
    stripe_payment_intent_id    VARCHAR(255) NOT NULL UNIQUE,
    stripe_customer_id          VARCHAR(255) NULL,
    amount                      DECIMAL(10, 2) NOT NULL,    -- in USD
    currency                    VARCHAR(10) NOT NULL DEFAULT 'usd',
    status                      ENUM('pending', 'succeeded', 'failed', 'refunded', 'cancelled') NOT NULL DEFAULT 'pending',
    payment_type                ENUM('subscription', 'credit_topup') NOT NULL,
    credits_granted             INT UNSIGNED NULL,          -- credits given for this payment
    metadata                    JSON NULL,
    created_at                  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at                  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_payments_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_payments_user_id (user_id),
    INDEX idx_payments_status (status),
    INDEX idx_payments_created_at (created_at)
) ENGINE=InnoDB;

-- =============================================================
-- 7. JOBS (Lead Generation Jobs)
-- =============================================================
CREATE TABLE jobs (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             BIGINT UNSIGNED NOT NULL,
    title               VARCHAR(255) NULL,              -- optional user-defined name
    category            VARCHAR(255) NOT NULL,          -- e.g., FinTech
    domain              VARCHAR(255) NOT NULL,          -- e.g., Banking
    geography           VARCHAR(255) NOT NULL,          -- e.g., USA
    status              ENUM(
                            'queued',
                            'crawling',
                            'cleansing',
                            'enriching',
                            'completed',
                            'failed'
                        ) NOT NULL DEFAULT 'queued',
    credits_cost        INT UNSIGNED NOT NULL DEFAULT 0,
    credits_deducted    BOOLEAN NOT NULL DEFAULT FALSE,
    total_leads         INT UNSIGNED NULL,              -- filled on completion
    error_message       TEXT NULL,
    celery_task_id      VARCHAR(255) NULL,              -- Celery task reference
    started_at          DATETIME NULL,
    completed_at        DATETIME NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_jobs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_jobs_user_id (user_id),
    INDEX idx_jobs_status (status),
    INDEX idx_jobs_created_at (created_at)
) ENGINE=InnoDB;

-- =============================================================
-- 8. LEADS (Individual Lead Records per Job)
-- =============================================================
CREATE TABLE leads (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    job_id              BIGINT UNSIGNED NOT NULL,
    first_name          VARCHAR(100) NULL,
    last_name           VARCHAR(100) NULL,
    full_name           VARCHAR(255) NULL,
    job_title           VARCHAR(255) NULL,
    seniority_level     ENUM(
                            'c_suite',
                            'vp',
                            'director',
                            'manager',
                            'individual_contributor',
                            'unknown'
                        ) NOT NULL DEFAULT 'unknown',
    company_name        VARCHAR(255) NULL,
    company_domain      VARCHAR(255) NULL,
    company_industry    VARCHAR(255) NULL,
    company_size        VARCHAR(50) NULL,               -- e.g., 1-10, 11-50, 51-200, 201-500, 500+
    email               VARCHAR(255) NULL,
    phone               VARCHAR(50) NULL,
    linkedin_url        VARCHAR(500) NULL,
    source_url          VARCHAR(1000) NULL,             -- where this lead was found
    geography           VARCHAR(255) NULL,
    enrichment_data     JSON NULL,                      -- buying intent, inferred needs, signals
    confidence_score    DECIMAL(3, 2) NULL,             -- 0.00 to 1.00
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_leads_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
    INDEX idx_leads_job_id (job_id),
    INDEX idx_leads_company_name (company_name),
    INDEX idx_leads_seniority_level (seniority_level)
) ENGINE=InnoDB;

-- =============================================================
-- 9. DOWNLOADS (File Download History)
-- =============================================================
CREATE TABLE downloads (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    job_id          BIGINT UNSIGNED NOT NULL,
    user_id         BIGINT UNSIGNED NOT NULL,
    file_format     ENUM('csv', 'xlsx') NOT NULL,
    file_path       VARCHAR(1000) NULL,                 -- S3 path or local path
    file_size_bytes BIGINT UNSIGNED NULL,
    downloaded_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_downloads_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
    CONSTRAINT fk_downloads_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_downloads_job_id (job_id),
    INDEX idx_downloads_user_id (user_id),
    INDEX idx_downloads_downloaded_at (downloaded_at)
) ENGINE=InnoDB;

-- =============================================================
-- 10. PITCH DOCUMENTS
-- =============================================================
CREATE TABLE IF NOT EXISTS pitch_documents (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             BIGINT UNSIGNED NOT NULL,
    job_id              BIGINT UNSIGNED NULL,
    title               VARCHAR(255) NOT NULL,
    category            VARCHAR(255) NOT NULL,
    domain              VARCHAR(255) NOT NULL,
    geography           VARCHAR(255) NOT NULL,
    sender_company      VARCHAR(255) NOT NULL,
    sender_name         VARCHAR(255) NOT NULL,
    sender_email        VARCHAR(255) NOT NULL,
    content_json        JSON NULL,
    file_path           VARCHAR(1000) NULL,
    file_size_bytes     BIGINT UNSIGNED NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_pitch_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_pitch_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE SET NULL,
    INDEX idx_pitch_user_id (user_id),
    INDEX idx_pitch_job_id (job_id)
) ENGINE=InnoDB;

-- =============================================================
-- 11. JOB PROFILES (one market/company profile per job)
-- =============================================================
CREATE TABLE IF NOT EXISTS job_profiles (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    job_id              BIGINT UNSIGNED NOT NULL UNIQUE,
    market_overview     TEXT NULL,
    key_players         JSON NULL,
    industry_trends     JSON NULL,
    decision_maker_insights JSON NULL,
    engagement_recommendations JSON NULL,
    content_json        JSON NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_profile_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- =============================================================
-- 12. EMAIL CAMPAIGNS
-- =============================================================
CREATE TABLE IF NOT EXISTS email_campaigns (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             BIGINT UNSIGNED NOT NULL,
    job_id              BIGINT UNSIGNED NOT NULL,
    name                VARCHAR(255) NOT NULL,
    subject             VARCHAR(500) NOT NULL,
    body_template       TEXT NOT NULL,
    from_name           VARCHAR(255) NOT NULL,
    from_email          VARCHAR(255) NOT NULL,
    status              ENUM('draft','sending','completed','failed') NOT NULL DEFAULT 'draft',
    total_recipients    INT UNSIGNED NOT NULL DEFAULT 0,
    sent_count          INT UNSIGNED NOT NULL DEFAULT 0,
    failed_count        INT UNSIGNED NOT NULL DEFAULT 0,
    scheduled_at        DATETIME NULL,
    started_at          DATETIME NULL,
    completed_at        DATETIME NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_campaign_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_campaign_job FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
    INDEX idx_campaign_user_id (user_id),
    INDEX idx_campaign_job_id (job_id),
    INDEX idx_campaign_status (status)
) ENGINE=InnoDB;

-- =============================================================
-- 13. EMAIL LOGS (per-lead send tracking)
-- =============================================================
CREATE TABLE IF NOT EXISTS email_logs (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    campaign_id         BIGINT UNSIGNED NOT NULL,
    lead_id             BIGINT UNSIGNED NOT NULL,
    email_address       VARCHAR(255) NOT NULL,
    personalized_subject VARCHAR(500) NULL,
    status              ENUM('pending','sent','failed','bounced') NOT NULL DEFAULT 'pending',
    error_message       TEXT NULL,
    sent_at             DATETIME NULL,
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_log_campaign FOREIGN KEY (campaign_id) REFERENCES email_campaigns(id) ON DELETE CASCADE,
    CONSTRAINT fk_log_lead FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE,
    INDEX idx_log_campaign_id (campaign_id),
    INDEX idx_log_status (status)
) ENGINE=InnoDB;
