-- How a card looks: how it shows progress, and whether its background is one color or runs into a second.
-- Cards made before this keep their dots on one flat color and their plain name. New ones start with icons and lettering.
-- A wide logo already spells the shop's name, so the card shows it alone.
DO $$
DECLARE place text;
BEGIN
    FOREACH place IN ARRAY ARRAY['shops', 'leads'] LOOP
        EXECUTE format($f$
            ALTER TABLE %I
                ADD COLUMN style text NOT NULL DEFAULT 'dots' CHECK (style IN ('icons', 'dots', 'number')),
                ADD COLUMN lettering text NOT NULL DEFAULT 'modern'
                    CHECK (lettering IN ('modern', 'script', 'retro', 'classic', 'poster', 'vintage', 'soft', 'fine')),
                ADD COLUMN fill text NOT NULL DEFAULT 'solid' CHECK (fill IN ('solid', 'gradient')),
                ADD COLUMN color2 text NOT NULL DEFAULT '#2f6b45' CHECK (color2 ~ '^#[0-9a-f]{6}$'),
                ADD COLUMN shape text NOT NULL DEFAULT 'round' CHECK (shape IN ('round', 'square'))$f$, place);
        EXECUTE format('UPDATE %I SET color2 = color', place);
        EXECUTE format('ALTER TABLE %I ALTER COLUMN style SET DEFAULT ''icons'', ALTER COLUMN lettering SET DEFAULT ''retro''', place);
    END LOOP;
    ALTER TABLE shops ADD COLUMN logo_wide boolean NOT NULL DEFAULT false;
END $$;
