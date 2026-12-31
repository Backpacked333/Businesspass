-- How a card looks: a scene painted from up to three colors, and the kind of glass its stamps are made of.
-- The names are the ones in static/glass.js. Cards made before this keep their one color and their stamp color.
DO $$
DECLARE place text;
BEGIN
    FOREACH place IN ARRAY ARRAY['shops', 'leads'] LOOP
        EXECUTE format($f$
            ALTER TABLE %I
                ADD COLUMN scene text NOT NULL DEFAULT 'solid' CHECK (scene IN ('solid', 'fade', 'aurora', 'silk', 'halo')),
                ADD COLUMN seed integer NOT NULL DEFAULT 0 CHECK (seed BETWEEN 0 AND 99),
                ADD COLUMN color2 text NOT NULL DEFAULT '#2f6b45' CHECK (color2 ~ '^#[0-9a-f]{6}$'),
                ADD COLUMN color3 text NOT NULL DEFAULT '#def893' CHECK (color3 ~ '^#[0-9a-f]{6}$'),
                ADD COLUMN glass text NOT NULL DEFAULT 'color' CHECK (glass IN ('clear', 'frost', 'color')),
                ADD COLUMN shape text NOT NULL DEFAULT 'round' CHECK (shape IN ('round', 'square'))$f$, place);
        EXECUTE format('UPDATE %I SET color2 = color, color3 = accent', place);
    END LOOP;
END $$;
