-- Lets a customer safely repeat a join whose reply was lost.
ALTER TABLE members ADD COLUMN join_key text;
CREATE UNIQUE INDEX members_join_key ON members (shop_id, join_key) WHERE join_key IS NOT NULL;
