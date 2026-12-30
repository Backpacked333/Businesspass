-- Apple and Google Wallet. A saved pass's row is also its place in the send queue.

ALTER TABLE shops
    ADD COLUMN wallet boolean NOT NULL DEFAULT false,
    ADD COLUMN address text NOT NULL DEFAULT '',
    ADD COLUMN phone text NOT NULL DEFAULT '',
    ADD COLUMN contact_email text NOT NULL DEFAULT '',
    ADD COLUMN latitude double precision CHECK (latitude BETWEEN -90 AND 90),
    ADD COLUMN longitude double precision CHECK (longitude BETWEEN -180 AND 180),
    ADD CONSTRAINT shops_whole_location CHECK ((latitude IS NULL) = (longitude IS NULL));

-- Who signs passes. Without a shop, the connection is shared by all of them.
-- Keys are sealed with TAPT_SECRET. An Apple row waits for its certificate at first.
CREATE TABLE wallet_issuers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    platform text NOT NULL CHECK (platform IN ('apple', 'google')),
    shop_id bigint REFERENCES shops(id),
    identifier text NOT NULL DEFAULT '',
    team text NOT NULL DEFAULT '',
    sealed_key text,
    sealed_request text,
    certificate bytea,
    expires_at timestamptz,
    problem text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (sealed_key IS NULL OR identifier <> '')
);
CREATE UNIQUE INDEX wallet_issuers_one ON wallet_issuers (platform, coalesce(shop_id, 0));

CREATE TABLE wallet_passes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shop_id bigint NOT NULL REFERENCES shops(id),
    member_id bigint NOT NULL,
    issuer_id bigint NOT NULL REFERENCES wallet_issuers(id),
    platform text NOT NULL CHECK (platform IN ('apple', 'google')),
    serial text NOT NULL UNIQUE,
    token text NOT NULL,
    version bigint NOT NULL DEFAULT 1,
    changed_at timestamptz NOT NULL DEFAULT now(),
    quiet boolean NOT NULL DEFAULT true,
    fetched_at timestamptz,
    told text NOT NULL DEFAULT '',
    saved boolean NOT NULL DEFAULT false,
    void_at timestamptz,
    due_at timestamptz,
    busy_until timestamptz,
    attempts integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (shop_id, member_id) REFERENCES members(shop_id, id)
);
CREATE UNIQUE INDEX wallet_passes_current ON wallet_passes (member_id, platform) WHERE void_at IS NULL;
CREATE INDEX wallet_passes_shop ON wallet_passes (shop_id);
CREATE INDEX wallet_passes_issuer ON wallet_passes (issuer_id);
CREATE INDEX wallet_passes_due ON wallet_passes (due_at) WHERE due_at IS NOT NULL;

-- iPhones that hold a pass. Apple's push service reaches each by its token.
CREATE TABLE wallet_devices (
    device text NOT NULL,
    pass_id bigint NOT NULL REFERENCES wallet_passes(id) ON DELETE CASCADE,
    push_token text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (device, pass_id)
);
CREATE INDEX wallet_devices_pass ON wallet_devices (pass_id);

-- Google keeps each shop's look in a "class", which must be right before its cards are.
-- "sent" is a fingerprint of what Google last got, so any difference is noticed.
CREATE TABLE wallet_classes (
    shop_id bigint NOT NULL REFERENCES shops(id),
    issuer_id bigint NOT NULL REFERENCES wallet_issuers(id),
    sent text NOT NULL,
    PRIMARY KEY (shop_id, issuer_id)
);

ALTER TABLE wallet_issuers ENABLE ROW LEVEL SECURITY;
ALTER TABLE wallet_passes ENABLE ROW LEVEL SECURITY;
ALTER TABLE wallet_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE wallet_classes ENABLE ROW LEVEL SECURITY;
