ALTER TABLE users
    ADD COLUMN IF NOT EXISTS profile_image_url VARCHAR(2048);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    settings JSON NOT NULL DEFAULT '{}'::json
);

CREATE TABLE IF NOT EXISTS saved_trips (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    destination VARCHAR(150) NOT NULL,
    itinerary JSON NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_saved_trips_user_id ON saved_trips(user_id);
