-- The voice's own room. The door may write orders, but it can't change or delete them.
CREATE SCHEMA shop;

CREATE TABLE shop.people (
  name text PRIMARY KEY,  -- C-101, or somebody in the kitchen
  pin text NOT NULL,      -- its fingerprint (Argon2)
  role text NOT NULL CHECK (role IN ('customer', 'kitchen'))
);
CREATE TABLE shop.customers (
  id text PRIMARY KEY,
  home text NOT NULL, home_km int NOT NULL,
  office text, office_km int
);
CREATE TABLE shop.calls (
  id uuid PRIMARY KEY,
  customer text NOT NULL REFERENCES shop.customers,
  house text NOT NULL,    -- which of the two houses took it, and which version was in there
  started timestamptz NOT NULL DEFAULT now(),
  ended timestamptz,
  result text,            -- order, person, none, hung up
  waits jsonb, read_by jsonb
);
CREATE TABLE shop.lines (  -- who said what. Deleted after 30 days
  call uuid NOT NULL REFERENCES shop.calls ON DELETE CASCADE,
  at timestamptz NOT NULL, who text NOT NULL, words text NOT NULL
);
CREATE TABLE shop.orders (
  number bigint GENERATED ALWAYS AS IDENTITY (START WITH 204001) PRIMARY KEY,
  customer text NOT NULL REFERENCES shop.customers,
  call uuid UNIQUE,       -- one call, one order
  slip jsonb NOT NULL,
  address text NOT NULL,
  cents int NOT NULL CHECK (cents > 0),
  yes text NOT NULL,      -- the fingerprint of what the customer has said yes to
  state text NOT NULL DEFAULT 'new' CHECK (state IN ('new', 'cooking', 'on its way')),
  at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE shop.drafts (
  customer text PRIMARY KEY REFERENCES shop.customers,
  slip jsonb NOT NULL, place text NOT NULL, at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE shop.notes (  -- "please call this person back"
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  customer text NOT NULL REFERENCES shop.customers,
  call uuid, kind text NOT NULL, words text NOT NULL,
  done boolean NOT NULL DEFAULT false, at timestamptz NOT NULL DEFAULT now()
);

GRANT USAGE ON SCHEMA shop TO door;
GRANT SELECT ON ALL TABLES IN SCHEMA shop TO door;
GRANT INSERT ON shop.calls, shop.lines, shop.orders, shop.notes TO door;
GRANT UPDATE (ended, result, waits, read_by) ON shop.calls TO door;
GRANT UPDATE (state, call) ON shop.orders TO door;
GRANT UPDATE (done) ON shop.notes TO door;
GRANT INSERT, UPDATE, DELETE ON shop.drafts TO door;
ALTER ROLE door SET search_path = shop;
