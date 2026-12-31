-- Cards that shop owners design on the home page and send in. A row is deleted once it has been answered.
CREATE TABLE leads (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contact text NOT NULL CHECK (length(contact) BETWEEN 5 AND 254),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
    reward text NOT NULL CHECK (length(reward) BETWEEN 1 AND 60),
    goal integer NOT NULL CHECK (goal BETWEEN 2 AND 20),
    color text NOT NULL,
    accent text NOT NULL,
    mark text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE leads ENABLE ROW LEVEL SECURITY;
