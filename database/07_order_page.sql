CREATE INDEX IF NOT EXISTS ix_orders_tenant_page ON Orders(tenant_id, received_at DESC NULLS LAST, order_id DESC);
