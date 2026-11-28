-- Kestrel Couriers Dispatch database schema and seed data (Lesson L5.7).
-- Synthetic operational data only (zero PII, zero real domains).
-- Safe to re-run: idempotent DDL and ON CONFLICT DO NOTHING inserts.

CREATE TABLE IF NOT EXISTS parcels (
    tracking_id        VARCHAR(20) PRIMARY KEY,
    customer_id        VARCHAR(32) NOT NULL,
    origin_hub         VARCHAR(32) NOT NULL,
    destination_hub    VARCHAR(32) NOT NULL,
    status             VARCHAR(24) NOT NULL,
    delay_hours        INTEGER NOT NULL DEFAULT 0,
    declared_value_usd NUMERIC(8, 2) NOT NULL,
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS refund_requests (
    request_id      SERIAL PRIMARY KEY,
    tracking_id     VARCHAR(20) NOT NULL REFERENCES parcels(tracking_id),
    reason          TEXT NOT NULL,
    requested_usd   NUMERIC(8, 2) NOT NULL,
    approval_status VARCHAR(24) NOT NULL DEFAULT 'PENDING_SUPERVISOR',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO parcels (
    tracking_id, customer_id, origin_hub, destination_hub,
    status, delay_hours, declared_value_usd
) VALUES
  ('KC-88412', 'cust-1042', 'ORD-HUB', 'BOS-HUB', 'DELAYED',    18, 420.00),
  ('KC-88419', 'cust-1042', 'ORD-HUB', 'NYC-HUB', 'DELAYED',     9,  85.00),
  ('KC-88425', 'cust-2088', 'ORD-HUB', 'DEN-HUB', 'IN_TRANSIT',  0, 150.00),
  ('KC-88431', 'cust-2088', 'DFW-HUB', 'ATL-HUB', 'DELAYED',    26, 610.00),
  ('KC-88440', 'cust-3015', 'SFO-HUB', 'SEA-HUB', 'DELIVERED',   0,  45.00),
  ('KC-88452', 'cust-3015', 'ORD-HUB', 'MIA-HUB', 'DELAYED',    14, 195.00)
ON CONFLICT (tracking_id) DO NOTHING;
