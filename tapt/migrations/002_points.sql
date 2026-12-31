-- Points cards. Earning is still a 'visit' and using a reward is still a
-- 'redeem', so undo, retries and reports work the same for both kinds.

ALTER TABLE shops
    ADD COLUMN kind text NOT NULL DEFAULT 'punch' CHECK (kind IN ('punch', 'points')),
    ADD COLUMN points_per_dollar integer NOT NULL DEFAULT 1 CHECK (points_per_dollar BETWEEN 1 AND 100),
    ALTER COLUMN goal DROP NOT NULL,
    ALTER COLUMN reward DROP NOT NULL,
    ADD CONSTRAINT shops_punch_needs_goal
        CHECK (kind = 'points' OR (goal IS NOT NULL AND reward IS NOT NULL));

ALTER TABLE members ADD COLUMN points integer NOT NULL DEFAULT 0 CHECK (points >= 0);

-- Rewards a points shop offers. Removed ones are kept, because events refer to them.
CREATE TABLE prizes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shop_id bigint NOT NULL REFERENCES shops(id),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
    cost integer NOT NULL CHECK (cost BETWEEN 1 AND 100000),
    active boolean NOT NULL DEFAULT true,
    UNIQUE (shop_id, id)
);
ALTER TABLE prizes ENABLE ROW LEVEL SECURITY;

ALTER TABLE events
    ADD COLUMN points_delta integer NOT NULL DEFAULT 0,
    ADD COLUMN points_after integer NOT NULL DEFAULT 0,
    ADD COLUMN amount_cents integer CHECK (amount_cents > 0),
    ADD COLUMN prize_id bigint,
    ADD COLUMN prize_name text,
    ADD FOREIGN KEY (shop_id, prize_id) REFERENCES prizes(shop_id, id);
