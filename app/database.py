"""
NetSync Database - MongoDB connection and initialization using Motor async driver.
"""

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from app.config import settings

client: AsyncIOMotorClient = None
database: AsyncIOMotorDatabase = None


async def connect_to_mongodb():
    """Create MongoDB connection."""
    global client, database
    client = AsyncIOMotorClient(settings.MONGODB_URL)
    database = client[settings.MONGODB_DB_NAME]

    # Create indexes
    await database.users.create_index("email", unique=True)
    await database.events.create_index("organizer_id")
    await database.events.create_index("slug", unique=True)
    await database.sessions.create_index("event_id")
    await database.tickets.create_index("event_id")
    await database.registrations.create_index([("user_id", 1), ("event_id", 1)], unique=True)
    await database.polls.create_index("event_id")
    await database.messages.create_index("event_id")

    print(f"✅ Connected to MongoDB: {settings.MONGODB_DB_NAME}")


async def close_mongodb_connection():
    """Close MongoDB connection."""
    global client
    if client:
        client.close()
        print("🔌 MongoDB connection closed")


def get_database() -> AsyncIOMotorDatabase:
    """Get database instance."""
    return database


# Collection helpers
def get_collection(name: str):
    """Get a specific collection."""
    return database[name]
