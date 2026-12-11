-- Run AFTER creating a dedicated LOGIN role named flame_api with a generated
-- password via a secure admin session. Never paste that password in source.
-- The API role must NOT be a superuser, table owner, or BYPASSRLS role.
BEGIN;
GRANT USAGE ON SCHEMA flame TO flame_api;
GRANT SELECT, INSERT, UPDATE ON flame.profiles TO flame_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON flame.photos TO flame_api;
GRANT SELECT, INSERT, UPDATE ON flame.swipes TO flame_api;
GRANT SELECT, INSERT, DELETE ON flame.matches TO flame_api;
GRANT SELECT, INSERT ON flame.messages TO flame_api;
GRANT SELECT, INSERT ON flame.blocks TO flame_api;
GRANT INSERT ON flame.reports TO flame_api;
GRANT SELECT, INSERT, UPDATE ON flame.rate_limits TO flame_api;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA flame TO flame_api;
-- Backend-only role: FastAPI enforces ownership and pair authorization.
-- No policies for anon/authenticated; direct Data API access is denied.
CREATE POLICY api_profiles ON flame.profiles TO flame_api USING (true) WITH CHECK (true);
CREATE POLICY api_photos ON flame.photos TO flame_api USING (true) WITH CHECK (true);
CREATE POLICY api_swipes ON flame.swipes TO flame_api USING (true) WITH CHECK (true);
CREATE POLICY api_matches ON flame.matches TO flame_api USING (true) WITH CHECK (true);
CREATE POLICY api_messages ON flame.messages TO flame_api USING (true) WITH CHECK (true);
CREATE POLICY api_blocks ON flame.blocks TO flame_api USING (true) WITH CHECK (true);
CREATE POLICY api_reports ON flame.reports FOR INSERT TO flame_api WITH CHECK (true);
CREATE POLICY api_rate_limits ON flame.rate_limits TO flame_api USING (true) WITH CHECK (true);
COMMIT;
