-- The shape a shop punches its cards with. The names are the keys in static/marks.js.
ALTER TABLE shops ADD COLUMN mark text NOT NULL DEFAULT 'star' CHECK (mark ~ '^[a-z-]{2,20}$');
