CREATE TABLE customers (
    customer_id BIGINT PRIMARY KEY,
    acquired_on DATE NOT NULL,
    region VARCHAR NOT NULL CHECK (region IN ('NA', 'EMEA', 'APAC'))
);
CREATE TABLE subscriptions (
    subscription_id BIGINT PRIMARY KEY,
    customer_id BIGINT UNIQUE NOT NULL REFERENCES customers(customer_id),
    started_at TIMESTAMP NOT NULL,
    ended_at TIMESTAMP,
    plan VARCHAR NOT NULL CHECK (plan IN ('basic', 'pro', 'team')),
    monthly_price DECIMAL(10,2) NOT NULL CHECK (monthly_price > 0),
    CHECK (ended_at IS NULL OR ended_at > started_at)
);
CREATE TABLE transactions (
    transaction_id BIGINT PRIMARY KEY,
    subscription_id BIGINT NOT NULL REFERENCES subscriptions(subscription_id),
    billed_at TIMESTAMP NOT NULL,
    amount DECIMAL(10,2) NOT NULL CHECK (amount > 0),
    status VARCHAR NOT NULL CHECK (status IN ('paid', 'failed'))
);
CREATE TABLE product_events (
    event_id BIGINT PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES customers(customer_id),
    occurred_at TIMESTAMP NOT NULL,
    event_type VARCHAR NOT NULL CHECK (event_type IN ('session', 'search', 'export')),
    device VARCHAR CHECK (device IN ('desktop', 'mobile'))
);
CREATE TABLE support_tickets (
    ticket_id BIGINT PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES customers(customer_id),
    opened_at TIMESTAMP NOT NULL,
    category VARCHAR NOT NULL CHECK (category IN ('billing', 'onboarding', 'technical'))
);
CREATE TABLE experiment_assignments (
    customer_id BIGINT REFERENCES customers(customer_id),
    experiment_id VARCHAR CHECK (experiment_id = 'onboarding_v1'),
    assigned_at TIMESTAMP NOT NULL,
    variant VARCHAR NOT NULL CHECK (variant IN ('control', 'treatment')),
    PRIMARY KEY (customer_id, experiment_id)
);
CREATE TABLE churn_events (
    customer_id BIGINT PRIMARY KEY REFERENCES customers(customer_id),
    churned_at TIMESTAMP NOT NULL
);
