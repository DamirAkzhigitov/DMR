from django.db import migrations

FORWARD = """
CREATE FUNCTION market_protect_approved_session() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.approved_at IS NOT NULL THEN
        RAISE EXCEPTION 'An approved DMR session is immutable' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER market_approved_session_guard
BEFORE UPDATE OR DELETE ON market_marketsession
FOR EACH ROW EXECUTE FUNCTION market_protect_approved_session();

CREATE FUNCTION market_protect_approved_ticks() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    session_ids bigint[];
BEGIN
    IF TG_OP = 'INSERT' THEN
        session_ids := ARRAY[NEW.session_id];
    ELSIF TG_OP = 'DELETE' THEN
        session_ids := ARRAY[OLD.session_id];
    ELSE
        session_ids := ARRAY[OLD.session_id, NEW.session_id];
    END IF;
    -- Serialize draft edits with approval's exclusive lock until validation commits.
    IF EXISTS (
        SELECT 1 FROM (
            SELECT approved_at FROM market_marketsession
            WHERE id = ANY(session_ids) ORDER BY id FOR SHARE
        ) AS parents WHERE approved_at IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'An approved DMR tape is immutable' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER market_approved_tape_guard
BEFORE INSERT OR UPDATE OR DELETE ON market_tick
FOR EACH ROW EXECUTE FUNCTION market_protect_approved_ticks();
"""

REVERSE = """
DROP TRIGGER market_approved_tape_guard ON market_tick;
DROP FUNCTION market_protect_approved_ticks();
DROP TRIGGER market_approved_session_guard ON market_marketsession;
DROP FUNCTION market_protect_approved_session();
"""


class Migration(migrations.Migration):
    dependencies = [("market", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
