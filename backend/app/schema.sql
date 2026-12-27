CREATE TABLE IF NOT EXISTS dataset_versions (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS feature_schemas (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS training_runs (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS model_versions (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON model_versions ((doc->>'state')) WHERE doc->>'state'='active';
CREATE TABLE IF NOT EXISTS threshold_policies (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS predictions (
 id text PRIMARY KEY, doc jsonb NOT NULL, created_at timestamptz DEFAULT now(),
 CHECK (doc ?& ARRAY['model','schema','policy','input_hash','served','probability','band','latency_ms','request_id','data','code'])
);
CREATE INDEX IF NOT EXISTS by_request ON predictions ((doc->>'request_id'));
CREATE TABLE IF NOT EXISTS labels (id text PRIMARY KEY REFERENCES predictions, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS shadow_runs (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS monitoring_snapshots (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS golden_cases (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS eval_runs (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS batches (id text PRIMARY KEY, doc jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
CREATE OR REPLACE FUNCTION block_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'append-only'; END; $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['audit_log','predictions','labels','threshold_policies','shadow_runs','batches','monitoring_snapshots','eval_runs'] LOOP
 IF NOT EXISTS (SELECT FROM pg_trigger WHERE tgrelid=t::regclass AND tgname='immutable') THEN
 EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON %I FOR EACH STATEMENT EXECUTE FUNCTION block_mutation()',t);
 END IF;
 END LOOP;
END $$;

CREATE TABLE IF NOT EXISTS service_stats (
  at timestamptz NOT NULL DEFAULT now(),
  status integer NOT NULL,
  elapsed double precision NOT NULL
);
