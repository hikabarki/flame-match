-- Run as a restricted maintenance/operator role on a scheduled basis.
DELETE FROM flame.rate_limits WHERE window_start < now() - INTERVAL '1 day';
-- Review reports via an authorized moderation console or secure admin session.
-- SELECT id, actor, target, reason, created_at FROM flame.reports WHERE status='pending' ORDER BY created_at LIMIT 50;
