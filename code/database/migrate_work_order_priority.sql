-- Add a user-selected priority snapshot to existing work orders without deleting rows.
-- Safe to run repeatedly against MySQL 8. Execute while connected to campus_repair_nlp.

SET @has_work_order_priority := (
  SELECT COUNT(*)
  FROM INFORMATION_SCHEMA.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'work_orders'
    AND COLUMN_NAME = 'priority'
);

SET @add_priority_sql := IF(
  @has_work_order_priority = 0,
  'ALTER TABLE work_orders ADD COLUMN priority VARCHAR(16) NOT NULL DEFAULT ''normal'' AFTER summary',
  'SELECT ''work_orders.priority already exists'' AS migration_status'
);
PREPARE add_priority_statement FROM @add_priority_sql;
EXECUTE add_priority_statement;
DEALLOCATE PREPARE add_priority_statement;

-- On first migration only, initialize each existing work-order snapshot from its report.
SET @backfill_priority_sql := IF(
  @has_work_order_priority = 0,
  'UPDATE work_orders AS wo JOIN repair_reports AS rr ON rr.id = wo.report_id SET wo.priority = rr.priority',
  'SELECT ''existing work-order priorities preserved'' AS migration_status'
);
PREPARE backfill_priority_statement FROM @backfill_priority_sql;
EXECUTE backfill_priority_statement;
DEALLOCATE PREPARE backfill_priority_statement;
