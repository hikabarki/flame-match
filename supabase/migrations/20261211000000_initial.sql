-- Apply as migration owner in a new Supabase project, never as flame_api.
-- This app deliberately keeps all dating data outside the exposed public schema.
BEGIN;
CREATE SCHEMA flame;
REVOKE ALL ON SCHEMA flame FROM PUBLIC, anon, authenticated;
CREATE TABLE flame.profiles (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 auth_id uuid NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
 name text NOT NULL CHECK (char_length(name) BETWEEN 2 AND 50),
 dob date NOT NULL CHECK (dob <= (CURRENT_DATE - INTERVAL '18 years')::date),
 gender text NOT NULL CHECK (gender IN ('woman','man','nonbinary','other')),
 interested text NOT NULL CHECK (interested IN ('woman','man','nonbinary','other','everyone')),
 city text NOT NULL DEFAULT '' CHECK (char_length(city)<=80),
 bio text NOT NULL DEFAULT '' CHECK (char_length(bio)<=500),
 interests text[] NOT NULL DEFAULT '{}' CHECK (cardinality(interests)<=8),
 min_age integer NOT NULL DEFAULT 18 CHECK (min_age BETWEEN 18 AND 120),
 max_age integer NOT NULL DEFAULT 80 CHECK (max_age BETWEEN min_age AND 120),
 active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE flame.photos (
 profile_id bigint PRIMARY KEY REFERENCES flame.profiles(id) ON DELETE CASCADE,
 content bytea NOT NULL CHECK (octet_length(content) BETWEEN 1 AND 2000000)
);
CREATE TABLE flame.swipes (
 actor bigint REFERENCES flame.profiles(id) ON DELETE CASCADE,
 target bigint REFERENCES flame.profiles(id) ON DELETE CASCADE,
 decision text NOT NULL CHECK (decision IN ('like','pass')),
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(actor,target), CHECK(actor<>target)
);
CREATE TABLE flame.matches (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 a bigint NOT NULL REFERENCES flame.profiles(id) ON DELETE CASCADE,
 b bigint NOT NULL REFERENCES flame.profiles(id) ON DELETE CASCADE,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(a,b), CHECK(a<b)
);
CREATE TABLE flame.messages (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 match_id bigint NOT NULL REFERENCES flame.matches(id) ON DELETE CASCADE,
 sender bigint NOT NULL REFERENCES flame.profiles(id) ON DELETE CASCADE,
 body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE flame.blocks (
 actor bigint REFERENCES flame.profiles(id) ON DELETE CASCADE,
 target bigint REFERENCES flame.profiles(id) ON DELETE CASCADE,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(actor,target), CHECK(actor<>target)
);
CREATE TABLE flame.reports (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 actor bigint REFERENCES flame.profiles(id) ON DELETE SET NULL,
 target bigint REFERENCES flame.profiles(id) ON DELETE SET NULL,
 reason text NOT NULL CHECK(char_length(reason) BETWEEN 3 AND 500),
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','reviewed','dismissed')),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE flame.rate_limits (
 profile_id bigint REFERENCES flame.profiles(id) ON DELETE CASCADE,
 action text NOT NULL,
 window_start timestamptz NOT NULL,
 count integer NOT NULL CHECK(count>0), PRIMARY KEY(profile_id,action,window_start)
);
CREATE INDEX profiles_active_gender_id ON flame.profiles(gender,id DESC) WHERE active;
CREATE INDEX swipes_target ON flame.swipes(target);
CREATE INDEX matches_b ON flame.matches(b,id DESC);
CREATE INDEX messages_match_id ON flame.messages(match_id,id DESC);
CREATE INDEX messages_sender ON flame.messages(sender);
CREATE INDEX blocks_target ON flame.blocks(target);
CREATE INDEX reports_actor ON flame.reports(actor);
CREATE INDEX reports_target ON flame.reports(target);
CREATE INDEX reports_queue ON flame.reports(status,created_at);
CREATE INDEX rate_limits_expiry ON flame.rate_limits(window_start);
-- No browser role gets table grants or policies. API role is created separately.
ALTER TABLE flame.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE flame.photos ENABLE ROW LEVEL SECURITY;
ALTER TABLE flame.swipes ENABLE ROW LEVEL SECURITY;
ALTER TABLE flame.matches ENABLE ROW LEVEL SECURITY;
ALTER TABLE flame.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE flame.blocks ENABLE ROW LEVEL SECURITY;
ALTER TABLE flame.reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE flame.rate_limits ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA flame FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA flame FROM PUBLIC, anon, authenticated;
COMMIT;
