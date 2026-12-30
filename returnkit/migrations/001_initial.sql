-- Every shop-owned row carries shop_id. Composite foreign keys make a
-- cross-shop reference impossible, even if application code has a bug.

CREATE TABLE shops (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$'),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused')),
    goal integer NOT NULL CHECK (goal BETWEEN 2 AND 20),
    reward text NOT NULL CHECK (length(reward) BETWEEN 1 AND 60),
    color text NOT NULL DEFAULT '#153821' CHECK (color ~ '^#[0-9a-f]{6}$'),
    accent text NOT NULL DEFAULT '#def893' CHECK (accent ~ '^#[0-9a-f]{6}$'),
    timezone text NOT NULL DEFAULT 'America/New_York',
    wait_minutes integer NOT NULL DEFAULT 30 CHECK (wait_minutes BETWEEN 0 AND 1440),
    require_receipt boolean NOT NULL DEFAULT false,
    menu_url text NOT NULL DEFAULT '',
    review_url text NOT NULL DEFAULT '',
    instagram_url text NOT NULL DEFAULT '',
    link_label text NOT NULL DEFAULT '',
    link_url text NOT NULL DEFAULT '',
    logo bytea,
    logo_tag text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE members (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shop_id bigint NOT NULL REFERENCES shops(id),
    code text NOT NULL,
    stamps integer NOT NULL DEFAULT 0 CHECK (stamps >= 0),
    rewards integer NOT NULL DEFAULT 0 CHECK (rewards >= 0),
    visits integer NOT NULL DEFAULT 0 CHECK (visits >= 0),
    name text NOT NULL DEFAULT '',
    email text NOT NULL DEFAULT '',
    marketing_at timestamptz,
    joined_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (shop_id, id),
    UNIQUE (shop_id, code)
);
CREATE INDEX members_email ON members (shop_id, lower(email)) WHERE email <> '';

CREATE TABLE accounts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL,
    name text NOT NULL DEFAULT '',
    role text NOT NULL CHECK (role IN ('operator', 'owner')),
    password_hash text,
    totp_secret text,
    totp_step bigint NOT NULL DEFAULT 0,
    disabled_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX accounts_email ON accounts (lower(email));

CREATE TABLE account_shops (
    account_id bigint NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    shop_id bigint NOT NULL REFERENCES shops(id),
    PRIMARY KEY (account_id, shop_id)
);

CREATE TABLE devices (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shop_id bigint NOT NULL REFERENCES shops(id),
    label text NOT NULL,
    token_hash text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    UNIQUE (shop_id, id)
);

CREATE TABLE staff (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shop_id bigint NOT NULL REFERENCES shops(id),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 40),
    pin_hash text NOT NULL,
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (shop_id, id)
);

-- Append-only. Resulting balances are kept so a retried request can return
-- the original answer.
CREATE TABLE events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shop_id bigint NOT NULL REFERENCES shops(id),
    member_id bigint NOT NULL,
    action text NOT NULL CHECK (action IN ('visit', 'redeem', 'undo', 'replace')),
    key text NOT NULL CHECK (length(key) BETWEEN 8 AND 64),
    undoes bigint UNIQUE REFERENCES events(id),
    staff_id bigint,
    device_id bigint,
    receipt text,
    override boolean NOT NULL DEFAULT false,
    stamps_delta integer NOT NULL DEFAULT 0,
    rewards_delta integer NOT NULL DEFAULT 0,
    visits_delta integer NOT NULL DEFAULT 0,
    stamps_after integer NOT NULL,
    rewards_after integer NOT NULL,
    visits_after integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (shop_id, key),
    UNIQUE (shop_id, id),
    CHECK ((action = 'undo') = (undoes IS NOT NULL)),
    FOREIGN KEY (shop_id, member_id) REFERENCES members(shop_id, id),
    FOREIGN KEY (shop_id, staff_id) REFERENCES staff(shop_id, id),
    FOREIGN KEY (shop_id, device_id) REFERENCES devices(shop_id, id)
);
CREATE INDEX events_member ON events (shop_id, member_id, id DESC);
CREATE INDEX events_time ON events (shop_id, created_at);

-- Receipts in current use. Undoing an action releases its receipt.
CREATE TABLE receipts (
    shop_id bigint NOT NULL,
    receipt text NOT NULL CHECK (length(receipt) BETWEEN 1 AND 64),
    event_id bigint NOT NULL,
    PRIMARY KEY (shop_id, receipt),
    FOREIGN KEY (shop_id, event_id) REFERENCES events(shop_id, id)
);
CREATE INDEX receipts_event ON receipts (shop_id, event_id);

-- Only hashes of tokens are stored, for sessions and for one-time links.
CREATE TABLE sessions (
    token_hash text PRIMARY KEY,
    account_id bigint REFERENCES accounts(id) ON DELETE CASCADE,
    staff_id bigint REFERENCES staff(id) ON DELETE CASCADE,
    device_id bigint REFERENCES devices(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL,
    CHECK ((account_id IS NOT NULL AND staff_id IS NULL AND device_id IS NULL)
        OR (account_id IS NULL AND staff_id IS NOT NULL AND device_id IS NOT NULL))
);
CREATE INDEX sessions_account ON sessions (account_id);
CREATE INDEX sessions_staff ON sessions (staff_id);
CREATE INDEX sessions_device ON sessions (device_id);

CREATE TABLE links (
    token_hash text PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('welcome', 'pair')),
    account_id bigint REFERENCES accounts(id) ON DELETE CASCADE,
    shop_id bigint REFERENCES shops(id),
    label text NOT NULL DEFAULT '',
    totp_secret text,
    expires_at timestamptz NOT NULL,
    CHECK ((kind = 'welcome') = (account_id IS NOT NULL)),
    CHECK ((kind = 'pair') = (shop_id IS NOT NULL))
);
CREATE INDEX links_account ON links (account_id);

CREATE TABLE throttles (
    key text PRIMARY KEY,
    started_at timestamptz NOT NULL DEFAULT now(),
    hits integer NOT NULL
);

CREATE TABLE audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shop_id bigint REFERENCES shops(id),
    account_id bigint REFERENCES accounts(id) ON DELETE SET NULL,
    action text NOT NULL,
    detail text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_shop ON audit (shop_id, id DESC);

-- Supabase publishes tables in "public" through its own API. With row-level
-- security on and no policies, that API can read and write nothing. The app
-- connects as the table owner, which these rules do not restrict.
DO $$
DECLARE t text;
BEGIN
    FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = current_schema() LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    END LOOP;
END $$;
