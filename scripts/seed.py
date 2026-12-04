"""Insert sample quests: python -m scripts.seed"""

from app import db
from app import repository as repo
from app.services import auth

SAMPLES = [
    (
        "drowned city smugglers",
        12,
        "mysterious",
        {
            "title": "The Tidewater Ledger",
            "hook": "A courier pays in coins minted next year.",
            "difficulty": 3,
            "objectives": [
                {"id": "o1", "text": "Find the courier", "type": "explore"},
                {"id": "o2", "text": "Decode the ledger", "type": "puzzle"},
            ],
            "branches": [{"if": "ledger burned", "then": "smugglers turn hostile"}],
            "rewards": ["Brass compass"],
        },
    ),
    (
        "frozen mine rescue",
        5,
        "heroic",
        {
            "title": "Ice Below",
            "hook": "Twelve miners are sealed behind a collapse.",
            "difficulty": 2,
            "objectives": [
                {"id": "o1", "text": "Clear the shaft", "type": "fetch"},
                {"id": "o2", "text": "Defeat the frost wyrm", "type": "kill"},
            ],
            "branches": [{"if": "wyrm spared", "then": "miners offer a secret route"}],
            "rewards": ["Miner's lantern"],
        },
    ),
]

if __name__ == "__main__":
    db.init()
    email, password = "demo@example.com", "demo-password-123"
    user = repo.get_user_by_email(email)
    uid = user["id"] if user else repo.create_user(email, auth.hash_password(password))
    print(f"demo user: {email} / {password} (change this outside local development)")
    for theme, level, tone, body in SAMPLES:
        print("seeded quest", repo.save_quest(uid, theme, level, tone, body))
