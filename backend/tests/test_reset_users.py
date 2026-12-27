from sqlalchemy import create_engine, text

from scripts.reset_users import delete_user_data, user_dependent_tables


def test_reset_deletes_user_dependent_rows_and_preserves_skill_catalog():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT NOT NULL)"))
        connection.execute(text("CREATE TABLE skills (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"))
        connection.execute(text(
            "CREATE TABLE exchange_requests ("
            "id INTEGER PRIMARY KEY, sender_id INTEGER REFERENCES users(id), "
            "skill_id INTEGER REFERENCES skills(id))"
        ))
        connection.execute(text(
            "CREATE TABLE sessions ("
            "id INTEGER PRIMARY KEY, exchange_request_id INTEGER REFERENCES exchange_requests(id), "
            "user_id INTEGER REFERENCES users(id))"
        ))
        connection.execute(text(
            "CREATE TABLE session_reminders ("
            "id INTEGER PRIMARY KEY, session_id INTEGER REFERENCES sessions(id), "
            "user_id INTEGER REFERENCES users(id))"
        ))
        connection.execute(text("INSERT INTO users VALUES (1, 'student@example.test')"))
        connection.execute(text("INSERT INTO skills VALUES (1, 'Python')"))
        connection.execute(text("INSERT INTO exchange_requests VALUES (1, 1, 1)"))
        connection.execute(text("INSERT INTO sessions VALUES (1, 1, 1)"))
        connection.execute(text("INSERT INTO session_reminders VALUES (1, 1, 1)"))

        tables, _ = user_dependent_tables(connection)
        assert set(tables) == {"exchange_requests", "sessions", "session_reminders"}
        deleted, skill_count, user_count = delete_user_data(connection)

        assert deleted == {"session_reminders": 1, "sessions": 1, "exchange_requests": 1, "users": 1}
        assert skill_count == 1
        assert user_count == 0
        assert connection.execute(text("SELECT COUNT(*) FROM skills")).scalar_one() == 1
    engine.dispose()
