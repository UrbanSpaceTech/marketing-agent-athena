-- A login that lets the marketing app read WhatsApp chats from the Sales database, and
-- nothing else: no phone numbers, no raw events, no writing. Run once on the `sales`
-- database as a Postgres admin, then give the login a password (see deploy/README.md).

CREATE ROLE marketing_chats_reader LOGIN;
ALTER ROLE marketing_chats_reader SET default_transaction_read_only = on;

DO $$ BEGIN
  EXECUTE format('GRANT CONNECT ON DATABASE %I TO marketing_chats_reader', current_database());
END $$;
GRANT USAGE ON SCHEMA public TO marketing_chats_reader;

GRANT SELECT (conversation_id, message_id, sender_type, sender_name, text, occurred_at, deleted_at)
  ON salesiq_messages TO marketing_chats_reader;
GRANT SELECT (conversation_id, visitor_name, deleted_at)
  ON salesiq_conversation_state TO marketing_chats_reader;
